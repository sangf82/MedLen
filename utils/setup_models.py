import os
import sys
import time
import threading
from pathlib import Path
from huggingface_hub import hf_hub_download
from dotenv import load_dotenv

load_dotenv()

class Spinner:
    """Minimal terminal spinner."""
    def __init__(self, message="Task"):
        self.message = message
        self.chars = ['|', '/', '-', '\\']
        self.running = False
        self.thread = None

    def _spin(self):
        idx = 0
        while self.running:
            sys.stdout.write(f"\r{self.chars[idx]} {self.message}...")
            sys.stdout.flush()
            idx = (idx + 1) % len(self.chars)
            time.sleep(0.1)

    def __enter__(self):
        self.running = True
        self.thread = threading.Thread(target=self._spin, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.running = False
        if self.thread: self.thread.join(timeout=0.2)
        sys.stdout.write("\r" + " " * (len(self.message) + 10) + "\r")
        sys.stdout.flush()

class ModelSetup:
    """Handles verification and downloading of model weights."""

    def __init__(self):
        self.repo = os.getenv("MODEL_REPO", "noctrex/Chandra-OCR-GGUF")
        self.models_dir = Path(os.getenv("MODELS_DIR", "models")).absolute()
        self.files = [
            os.getenv("MODEL_FILE", "Chandra-OCR-Q4_K_M.gguf"),
            os.getenv("MM_PROJ_FILE", "mmproj-F16.gguf")
        ]
        self.models_dir.mkdir(exist_ok=True)

    def run(self):
        print(f"[INFO] Checking workspace: {self.models_dir}")
        
        for filename in self.files:
            target = self.models_dir / filename
            if target.exists():
                print(f"[OK] {filename} is ready.")
                continue
            
            with Spinner(f"Downloading {filename}"):
                try:
                    hf_hub_download(
                        repo_id=self.repo,
                        filename=filename,
                        local_dir=self.models_dir,
                        local_dir_use_symlinks=False
                    )
                    print(f"[DONE] Downloaded {filename}")
                except Exception as e:
                    print(f"[FAIL] {filename}: {e}")

if __name__ == "__main__":
    setup = ModelSetup()
    setup.run()
    print("\n[INFO] Workspace ready.")
