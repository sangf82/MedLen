import easyocr

class OCREngine:
    def __init__(self, languages=['vi', 'en'], gpu=True):
        print(f"Initializing EasyOCR with languages={languages}, gpu={gpu}...")
        self.reader = easyocr.Reader(languages, gpu=gpu)

    def extract_text(self, image):
        """
        Extract text from an image (RGB numpy array).
        Returns a list of tuples: (bbox, text, confidence)
        bbox is [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
        """
        try:
            results = self.reader.readtext(image)
            return results
        except Exception as e:
            print(f"Error during OCR: {e}")
            return []
