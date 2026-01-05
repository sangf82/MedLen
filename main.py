import os
import sys
import re
import time
import argparse
import threading
import subprocess
from pathlib import Path
from dotenv import load_dotenv

# Import internal modules
from utils.resize import ImageProcessor
from utils.setup_models import ModelSetup
from utils.converter import VALID_FORMATS
from utils.ocr_client import OCRClient
from utils.parse_html import ContentFormatter
from utils.extractor import load_synonyms, extract_data, save_outputs, TableClassifier

load_dotenv()

class Spinner:
    """A simple terminal spinner for long-running tasks."""
    def __init__(self, message="Processing"):
        self.message = message
        self.chars = ['|', '/', '-', '\\', '|']
        self.idx = 0
        self.running = False
        self.thread = None

    def _spin(self):
        while self.running:
            sys.stdout.write(f"\r{self.chars[self.idx]} {self.message}...")
            sys.stdout.flush()
            self.idx = (self.idx + 1) % len(self.chars)
            time.sleep(0.1)

    def __enter__(self):
        self.running = True
        self.thread = threading.Thread(target=self._spin, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.running = False
        if self.thread:
            self.thread.join(timeout=0.2)
        sys.stdout.write("\r" + " " * (len(self.message) + 15) + "\r")
        sys.stdout.flush()



class MedLenPipeline:
    """Main controller for the medical OCR pipeline."""

    def __init__(self):
        self.processor = ImageProcessor()
        self.ocr_client = OCRClient()
        self.model_setup = ModelSetup()
        self.formatter = ContentFormatter()
        
        self.input_dir = Path(os.getenv("INPUT_DIR", "database/input"))
        self.output_dir = Path(os.getenv("OUTPUT_DIR", "database/mid_ocr"))
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.mapping_dir = Path(os.getenv("MAPPING_CONTEXT_DIR", "mapping_context"))
        self.final_output_dir = Path(os.getenv("FINAL_OUTPUT_DIR", "database/output"))
        self.final_output_dir.mkdir(parents=True, exist_ok=True)
        
        print("[INFO] Loading synonyms for extraction...")
        self.lookup, self.ref_keys = load_synonyms(str(self.mapping_dir))
        
        # Initialize Classifier once to cache embeddings
        self.classifier = TableClassifier(self.lookup, self.ref_keys)

    def _ensure_environment(self) -> bool:
        """Step 1 & 2: Check server availability, models, and Docker."""
        if self.ocr_client.is_healthy():
            return True

        print(f"[INFO] OCR Server not found. Checking models...")
        self.model_setup.run()

        print(f"[BUSY] Starting Docker environment...")
        try:
            subprocess.Popen(
                ["docker-compose", "up", "-d"], 
                stdout=subprocess.DEVNULL, 
                stderr=subprocess.DEVNULL
            )
            
            with Spinner("Waiting for OCR Server to wake up"):
                max_retries = 30
                for _ in range(max_retries):
                    if self.ocr_client.is_healthy():
                        print(f"\n[OK] Server is ready.")
                        return True
                    time.sleep(5)
                
                print(f"\n[FAIL] Server failed to start after {max_retries * 5}s.")
                return False
        except Exception as e:
            print(f"[FAIL] Could not start Docker: {e}")
            return False

    def run_file(self, file_path: str) -> bool:
        """Run the full pipeline on a single file."""
        path = Path(file_path)
        if not path.exists():
            print(f"[FAIL] File not found: {path}")
            return False

        print(f"\n--- [START] Processing: {path.name} ---")

        # Phase 1: Environment Check
        print(f"[STEP] Phase 1/5: Validating Environment...")
        if not self._ensure_environment():
            return False

        # Phase 2: Preprocess
        print(f"[STEP] Phase 2/5: Image Preprocessing...")
        with Spinner(f"  Enhancing and Resizing"):
            try:
                mid_path = self.processor.process_for_ocr(str(path))
            except Exception as e:
                print(f"[FAIL] Preprocessing: {e}")
                return False

        # Phase 3: OCR Inference
        print(f"[STEP] Phase 3/5: Transcribing with Chandra GGUF...")
        with Spinner("  Extracting tables from image"):
            html_content = self.ocr_client.extract_tables(mid_path)
        
        if "OCR Error" in html_content:
            print(f"[FAIL] {html_content}")
            return False

        # Phase 4: Format & Save
        print(f"[STEP] Phase 4/5: Formatting results...")
        md_content = self.formatter.to_markdown(html_content)
        
        base = path.stem
        html_out = self.output_dir / f"{base}.html"
        md_out = self.output_dir / f"{base}.md"
        
        html_out.write_text(html_content, encoding="utf-8")
        md_out.write_text(md_content if md_content else html_content, encoding="utf-8")
        
        print(f"  > Output Saved: {md_out.name}")
        print(f"  > Format: HTML + Markdown")
        
        # Phase 5: Structured Extraction key mapping
        print(f"[STEP] Phase 5/5: Structured Data Extraction...")
        try:
            extraction_results = extract_data(str(html_out), self.lookup, self.ref_keys, classifier=self.classifier)
            save_outputs(extraction_results, str(self.final_output_dir), base)
            print(f"  > Structured data saved to {self.final_output_dir}")
        except Exception as e:
            print(f"[FAIL] Extraction failed: {e}")
            # Don't fail the whole pipeline if just extraction fails? 
            # Or maybe we should return False? Let's log and keep going but mark partial success if we tracked it.
            return False

        print(f"[DONE] File completed successfully.")
        return True

    def run_batch(self, limit: int = None):
        """Run pipeline on all valid images in the input directory."""
        print(f"=== [BATCH MODE] Starting OCR Pipeline ===")
        
        if not self.input_dir.exists():
            self.input_dir.mkdir(parents=True, exist_ok=True)
            print(f"[INFO] Created input folder: {self.input_dir}")
            return

        if not self._ensure_environment():
            return

        files = []
        for ext in VALID_FORMATS:
            files.extend(list(self.input_dir.glob(f"*{ext}")))
            files.extend(list(self.input_dir.glob(f"*{ext.upper()}")))

        if not files:
            print(f"[INFO] No files found in {self.input_dir}")
            return
        
        if limit and limit > 0:
            files = files[:limit]
            print(f"[LIMIT] Batch restrained to first {limit} images.")

        print(f"[INFO] Found {len(files)} target files.")
        print("-" * 40)
        
        success = 0
        for i, f in enumerate(files, 1):
            print(f"\n[{i}/{len(files)}] Current Queue")
            if self.run_file(str(f)):
                success += 1
        
        print(f"\n" + "=" * 40)
        print(f"SUMMARY: {success}/{len(files)} files processed successfully.")
        print(f"DIRECTORY: {self.output_dir.absolute()}")
        print("=" * 40)

def main():
    parser = argparse.ArgumentParser(description="MedLen Medical OCR Pipeline")
    parser.add_argument("--file", "-f", help="Path to a single image file to process")
    parser.add_argument("--limit", "-l", type=int, help="Limit number of files to process in batch mode")
    
    args = parser.parse_args()
    pipeline = MedLenPipeline()
    
    if args.file:
        pipeline.run_file(args.file)
    else:
        pipeline.run_batch(limit=args.limit)

if __name__ == "__main__":
    main()
