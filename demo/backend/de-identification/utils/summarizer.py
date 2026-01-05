import os
import json
import time
import google.generativeai as genai

class Summarizer:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        if self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel('gemini-2.5-flash')
        else:
            self.model = None

    def summarize_text(self, text_lines):
        """
        Process text lines into a structured text note using Gemini.
        text_lines: list of strings (already anonymized/filtered)
        """
        full_text = "\n".join(text_lines)
        
        if self.model:
            max_retries = 3
            retry_delay = 5
            
            for attempt in range(max_retries):
                try:
                    prompt = f"""
                    You are a medical assistant helper.
                    Below is the raw text extracted from a medical document (lab test, prescription, etc.). 
                    The patient's name and PII may have been removed or redacted.
                    
                    Please organize this information into a clean, structured study note.
                    - Group related tests together (e.g., Blood Count, Biochemistry).
                    - Use "Result: <Value> <Unit>" format where clear.
                    - Fix common OCR typos if obvious (e.g., 'G1uco' -> 'Glucose').
                    - Ignore random noise or page numbers.
                    
                    Raw Text:
                    {full_text}
                    
                    Format your response as a clear text document suitable for revision notes.
                    """
                    
                    response = self.model.generate_content(prompt)
                    return response.text.strip()
                except Exception as e:
                    if "429" in str(e):
                        print(f"  Summarizer Rate Limit (429). Retrying in {retry_delay}s... (Attempt {attempt+1}/{max_retries})")
                        time.sleep(retry_delay)
                        retry_delay *= 2
                    else:
                        print(f"  Summarizer API Error: {e}. Falling back to simple join.")
                        break
        
        # Fallback
        return full_text
