import cv2
import numpy as np
import pillow_heif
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
            # Regular image loading
            image = cv2.imread(path)
            if image is None:
                raise ValueError(f"Could not load image at {path}")
            # OpenCV loads in BGR, convert to RGB
            return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    except Exception as e:
        print(f"Error loading image {path}: {e}")
        return None

def save_image(image, path):
    """
    Save an image (RGB numpy array) to a path.
    """
    try:
        # Convert RGB to BGR for OpenCV
        bgr_image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        cv2.imwrite(path, bgr_image)
        return True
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
