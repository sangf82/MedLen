import cv2
import numpy as np
import os
import json
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

class Anonymizer:
    def __init__(self):
        # Configure Gemini
        self.client = None
        self.model = None  # Always initialize model attribute
        
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("WARNING: GEMINI_API_KEY not found in environment. PII detection will be limited to keywords.")
        else:
            try:
                self.client = genai.Client(api_key=api_key)
                self.model = True  # Flag to indicate Gemini is available
            except Exception as e:
                print(f"ERROR: Failed to initialize Gemini client: {e}")

        # Fallback Keywords
        self.sensitive_keywords = [
            'Họ tên', 'Name', 'Tuổi', 'Age', 'Năm sinh', 'DOB', 'Birth',
            'Giới tính', 'Sex', 'Gender', 'Địa chỉ', 'Address', 'Mã BN', 'ID',
            'SĐT', 'Tel', 'Phone', 'Chẩn đoán', 'Diagnosis'
        ]

    def analyze_text(self, ocr_results):
        """
        Identify sensitive items using Gemini API.
        Returns a list of INDICES in ocr_results that should be redacted.
        ocr_results: list of (bbox, text, prob)
        """
        if not ocr_results:
            return []

        sensitive_indices = []
        
        # Prepare text for Gemini
        # We send a list of "Index: Text" to the model
        text_segments = []
        for i, (bbox, text, prob) in enumerate(ocr_results):
            text_segments.append(f"{i}: {text}")
        
        full_text_payload = "\n".join(text_segments)
        
        if self.model and self.client:
            max_retries = 3
            retry_delay = 5  # Start with 5 seconds
            
            for attempt in range(max_retries):
                try:
                    prompt = f"""
                    You are a PII (Personally Identifiable Information) detection system for medical documents.
                    Below is a list of text segments extracted from a document, indexed by number.
                    
                    Identify the INDICES of segments that contain PII or PHI (Protected Health Information).
                    
                    Identify indices for:
                    - Patient Names
                    - Dates of Birth
                    - Patient IDs / Medical Record Numbers
                    - Phone Numbers
                    - Addresses
                    - Sex / Gender
                    
                    Do NOT flag medical labels (like "Glu", "Huyết học", "Result") or doctor names unless necessary. 
                    Focus on PATIENT privacy.
                    
                    Return the result as a raw JSON list of integers. Example: [1, 5, 6].
                    Do not explain.
                    
                    Segments:
                    {full_text_payload}
                    """
                    
                    response = self.client.models.generate_content(
                        model='gemini-2.0-flash',
                        config=types.GenerateContentConfig(
                            system_instruction="You are a PII detection system for medical documents. identified indices for: Patient Names, Dates of Birth, Patient IDs, Phone Numbers, Addresses, Sex/Gender."
                        ),
                        contents=prompt
                    )
                    response_text = response.text.strip()
                    
                    # Extract JSON from response (handle potential markdown formatting)
                    if "```json" in response_text:
                        response_text = response_text.split("```json")[1].split("```")[0].strip()
                    elif "```" in response_text:
                        response_text = response_text.split("```")[1].split("```")[0].strip()
                        
                    indices = json.loads(response_text)
                    print(f"  Gemini identified sensitive indices: {indices}")
                    
                    # Validate indices
                    valid_indices = [idx for idx in indices if isinstance(idx, int) and 0 <= idx < len(ocr_results)]
                    return valid_indices

                except Exception as e:
                    if "429" in str(e):
                        print(f"  Gemini Rate Limit (429). Retrying in {retry_delay}s... (Attempt {attempt+1}/{max_retries})")
                        time.sleep(retry_delay)
                        retry_delay *= 2
                    else:
                        print(f"  Gemini API Error: {e}. Falling back to keywords.")
                        break
        
        # Keyword-based fallback (Only if Gemini is NOT available/enabled)
        print("  Using keyword-based PII detection fallback...")
        for i, (bbox, text, prob) in enumerate(ocr_results):
            text_lower = text.lower()
            is_sensitive = False
            for kw in self.sensitive_keywords:
                if kw.lower() in text_lower:
                    is_sensitive = True
                    break
            
            if is_sensitive:
                sensitive_indices.append(i)
        
        return sensitive_indices

    def redact_image(self, image, bboxes, mode='blur'):
        """
        Redact the regions in image.
        bbox is [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
        """
        output_image = image.copy()
        
        for bbox in bboxes:
            # Extract coordinates
            # EasyOCR bbox is list of 4 points.
            # We need top-left and bottom-right for cv2.rectangle or blur
            pts = np.array(bbox, dtype=np.int32)
            
            x_min = np.min(pts[:, 0])
            x_max = np.max(pts[:, 0])
            y_min = np.min(pts[:, 1])
            y_max = np.max(pts[:, 1])
            
            # Clamp to image boundaries
            h, w = output_image.shape[:2]
            x_min = max(0, x_min)
            y_min = max(0, y_min)
            x_max = min(w, x_max)
            y_max = min(h, y_max)
            
            if mode == 'black':
                cv2.rectangle(output_image, (x_min, y_min), (x_max, y_max), (0, 0, 0), -1)
            elif mode == 'blur':
                # Gaussian blur
                roi = output_image[y_min:y_max, x_min:x_max]
                if roi.size > 0:
                    # Kernel size proportional to ROI size
                    k_w = (x_max - x_min) // 2 | 1
                    k_h = (y_max - y_min) // 2 | 1
                    blurred_roi = cv2.GaussianBlur(roi, (k_w, k_h), 0)
                    output_image[y_min:y_max, x_min:x_max] = blurred_roi
                    
        return output_image
