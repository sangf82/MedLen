import os
import cv2
import glob
from utils.image_processing import load_image, save_image, detect_faces
from utils.ocr_engine import OCREngine
from utils.anonymizer import Anonymizer
from utils.summarizer import Summarizer
from dotenv import load_dotenv

load_dotenv()

def main():
    # Setup paths
    DATA_DIR = 'data'
    OUTPUT_IMG_DIR = 'output/images'
    OUTPUT_NOTE_DIR = 'output/notes'
    
    os.makedirs(OUTPUT_IMG_DIR, exist_ok=True)
    os.makedirs(OUTPUT_NOTE_DIR, exist_ok=True)
    
    # Initialize engines
    ocr = OCREngine(languages=['vi', 'en'])
    anonymizer = Anonymizer()
    summarizer = Summarizer()
    
    # Get files (recursive or flat? Plan said List files in data/)
    # For now, flat list or simple walk. data/ has subdirs in the user's file list.
    # Let's simple walk
    files = []
    for root, dirs, filenames in os.walk(DATA_DIR):
        for filename in filenames:
            if filename.lower().endswith(('.jpg', '.jpeg', '.png', '.heic')):
                files.append(os.path.join(root, filename))
    
    print(f"Found {len(files)} images to process.")
    
    for idx, file_path in enumerate(files):
        print(f"[{idx+1}/{len(files)}] Processing {file_path}...")
        
        # 1. Load Image
        image = load_image(file_path)
        if image is None:
            continue
            
        # 2. Extract Text
        print("  Running OCR...")
        ocr_results = ocr.extract_text(image)
        
        # 3. Analyze for Sensitive Info
        print("  Analyzing text for PII...")
        sensitive_indices = anonymizer.analyze_text(ocr_results)
        
        # 4. Detect Faces
        print("  Detecting faces...")
        face_bboxes = detect_faces(image)
        
        # Get bboxes from sensitive indices
        text_bboxes = [ocr_results[i][0] for i in sensitive_indices]
        
        # Combine bboxes for redaction
        all_redact_bboxes = text_bboxes + face_bboxes
        print(f"  Found {len(text_bboxes)} text PII and {len(face_bboxes)} faces.")
        
        # 5. Redact Image
        anonymized_image = anonymizer.redact_image(image, all_redact_bboxes, mode='blur')
        
        # 6. Save Image
        base_name = os.path.basename(file_path)
        name_no_ext = os.path.splitext(base_name)[0]
        output_img_path = os.path.join(OUTPUT_IMG_DIR, name_no_ext + '_anon.jpg')
        
        save_image(anonymized_image, output_img_path)
        
        # 7. Summarize/Note
        # Filter out sensitive text using indices
        safe_text_lines = []
        for i, (bbox, text, prob) in enumerate(ocr_results):
            if i not in sensitive_indices:
                safe_text_lines.append(text)
        
        print("  Generating summary...")
        note_text = summarizer.summarize_text(safe_text_lines)
        note_path = os.path.join(OUTPUT_NOTE_DIR, name_no_ext + '.txt')
        
        with open(note_path, 'w', encoding='utf-8') as f:
            f.write(f"Source: {file_path}\n")
            f.write("-" * 20 + "\n")
            f.write(note_text)
            
        print(f"  Saved to {output_img_path}")

if __name__ == "__main__":
    main()
