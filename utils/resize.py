import os
from PIL import Image, ImageEnhance
from dotenv import load_dotenv
from .converter import convert_to_pil

load_dotenv()

class ImageProcessor:
    """Handles image preprocessing for OCR."""
    
    def __init__(self):
        self.max_edge = int(os.getenv("MAX_EDGE", "1120"))
        self.output_dir = os.getenv("MID_IMG_DIR", "database/mid_img")
        os.makedirs(self.output_dir, exist_ok=True)

    def process_for_ocr(self, input_path: str) -> str:
        """Enhance and resize image for optimal OCR extraction."""
        img = convert_to_pil(input_path)
        
        # Enhance for better OCR visibility
        img = ImageEnhance.Contrast(img).enhance(1.2)
        img = ImageEnhance.Sharpness(img).enhance(1.1)

        # Calculate dimensions (must be multiples of 28 for Qwen2-VL/Chandra)
        width, height = img.size
        scale = min(self.max_edge / max(width, height), 1.0)
        
        new_w = max(28, int(round(width * scale / 28) * 28))
        new_h = max(28, int(round(height * scale / 28) * 28))

        if (new_w, new_h) != (width, height):
            img = img.resize((new_w, new_h), resample=Image.Resampling.LANCZOS)

        # Generate output path
        base_name = os.path.splitext(os.path.basename(input_path))[0]
        output_path = os.path.join(self.output_dir, f"{base_name}.png")
        
        img.save(output_path, "PNG", optimize=True)
        return output_path
