import os
import shutil
from pathlib import Path

class CacheCleaner:
    """Utility to remove temporary python files and folders."""
    
    @staticmethod
    def clean(root_dir="."):
        root = Path(root_dir).absolute()
        print(f"[BUSY] Cleaning cache in {root}")
        
        count = 0
        for path in root.rglob("__pycache__"):
            if path.is_dir():
                try:
                    shutil.rmtree(path)
                    count += 1
                except Exception:
                    pass
                
        for path in root.rglob("*.pyc"):
            try:
                path.unlink()
            except Exception:
                pass
            
        print(f"[DONE] Removed {count} cache directories.")

if __name__ == "__main__":
    CacheCleaner.clean()
