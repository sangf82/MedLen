import os
import pillow_heif
from PIL import Image, ImageOps

# Register HEIC for PIL
pillow_heif.register_heif_opener()

VALID_FORMATS = {'.jpg', '.jpeg', '.heic', '.heif', '.tiff', '.tif', '.png'}

def convert_to_pil(image_path: str) -> Image.Image:
    """Load image from path and return normalized PIL Image."""
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"File not found: {image_path}")

    ext = os.path.splitext(image_path)[1].lower()
    if ext not in VALID_FORMATS:
        raise ValueError(f"Format {ext} not supported. Use: {VALID_FORMATS}")

    image = Image.open(image_path)
    image = ImageOps.exif_transpose(image)
    
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")
        
    return image
