import os
import base64
import requests

class OCRClient:
    """Client for interacting with the llama.cpp/vLLM server."""
    
    def __init__(self):
        self.api_base = os.getenv("LLAMA_API_BASE", "http://localhost:8204")
        self.timeout = 300
        self.prompt = (
            "You are a medical OCR expert. Extract all data tables from this image. "
            "Ignore software UI and monitor frames. Focus ONLY on results. "
            "Output in HTML format with exact values."
        )

    def is_healthy(self) -> bool:
        """Check if the OCR server is running and healthy."""
        try:
            # llama.cpp server health endpoint
            response = requests.get(f"{self.api_base}/health", timeout=5)
            return response.status_code == 200
        except:
            # Fallback for vLLM or standard OpenAI API
            try:
                response = requests.get(f"{self.api_base}/v1/models", timeout=5)
                return response.status_code == 200
            except:
                return False

    def _encode_image(self, path: str) -> str:
        """Encode image to base64."""
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")

    def extract_tables(self, image_path: str) -> str:
        """Send image to server and return HTML table content."""
        img_b64 = self._encode_image(image_path)
        
        payload = {
            "model": "chandra",
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}},
                    {"type": "text", "text": self.prompt}
                ]
            }],
            "max_tokens": 4096,
            "temperature": 0.1
        }

        try:
            response = requests.post(
                f"{self.api_base}/v1/chat/completions", 
                json=payload, 
                timeout=self.timeout
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            return f"OCR Error: {str(e)}"
