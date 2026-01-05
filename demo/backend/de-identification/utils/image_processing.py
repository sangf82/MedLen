import cv2
import numpy as np
import pillow_heif
import os
from PIL import Image

def load_image(path):
    """
    Load an image from a file path. Use pillow-heif for HEIC files.
    Returns a numpy array in RGB format.
    """
    try:
        if path.lower().endswith('.heic'):
            heif_file = pillow_heif.read_heif(path)
            image = Image.frombytes(
                heif_file.mode,
                heif_file.size,
                heif_file.data,
                "raw",
            )
            # Convert to RGB if not already
            if image.mode != 'RGB':
                image = image.convert('RGB')
            return np.array(image)
        else:
            # Regular image loading with Unicode support
            # cv2.imread doesn't support unicode paths on Windows.
            # Use numpy to read file to buffer, then decode.
            stream = open(path, "rb")
            bytes = bytearray(stream.read())
            numpyarray = np.asarray(bytes, dtype=np.uint8)
            image = cv2.imdecode(numpyarray, cv2.IMREAD_UNCHANGED)
            
            if image is None:
                raise ValueError(f"Could not load image at {path}")
                
            # OpenCV loads in BGR, convert to RGB
            # Check channels (if 4 channels, maybe RGBA)
            if len(image.shape) == 3:
                return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            elif len(image.shape) == 2: # Grayscale
                return cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
            else: # RGBA or others
                return cv2.cvtColor(image, cv2.COLOR_BGRA2RGB)
                
    except Exception as e:
        print(f"Error loading image {path}: {e}")
        return None

def save_image(image, path):
    """
    Save an image (RGB numpy array) to a path.
    """
    import os  # Ensure os is available
    try:
        # Convert RGB to BGR for OpenCV
        bgr_image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        
        # Ensure directory exists
        os.makedirs(os.path.dirname(path), exist_ok=True)
        
        # Use cv2.imencode + file write for Unicode support
        ext = os.path.splitext(path)[1]
        is_success, im_buf = cv2.imencode(ext, bgr_image)
        if is_success:
            im_buf.tofile(path)
            return True
        else:
            return False
    except Exception as e:
        print(f"Error saving image to {path}: {e}")
        return False

def detect_faces(image, scaleFactor=1.1, minNeighbors=5):
    """
    Detect faces in an image using OpenCV Haar Cascades.
    Returns list of bboxes [[x1, y1], [x2, y1], [x2, y2], [x1, y2]] (compatible with anonymizer)
    """
    try:
        # Load the cascade
        # We need to find where cv2 stores its data or use a local file.
        # usually cv2.data.haarcascades + 'haarcascade_frontalface_default.xml' works
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        face_cascade = cv2.CascadeClassifier(cascade_path)
        
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        faces = face_cascade.detectMultiScale(gray, scaleFactor, minNeighbors)
        
        bboxes = []
        for (x, y, w, h) in faces:
            # Convert xywh to 4 points polygon
            bboxes.append([[x, y], [x+w, y], [x+w, y+h], [x, y+h]])
            
        return bboxes
    except Exception as e:
        print(f"Error detecting faces: {e}")
        return []
