
import sys
import os
import shutil
import asyncio
import threading
from pathlib import Path
from typing import List
from contextlib import asynccontextmanager

from fastapi import FastAPI, BackgroundTasks, WebSocket, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.websockets import WebSocketDisconnect
from pydantic import BaseModel
import uvicorn
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

# Add project root to sys path
BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.append(str(BASE_DIR))

# Critical: Change CWD to root so main.py and utils can find 'database/', 'models/', etc.
os.chdir(BASE_DIR)

# Import the pipeline
from main import MedLenPipeline

# Global loop reference (hacky but works for simple script)
loop = None
pipeline_instance = None  # Singleton pipeline

@asynccontextmanager
async def lifespan(app: FastAPI):
    global loop, pipeline_instance
    loop = asyncio.get_event_loop()
    
    # Initialize pipeline ONCE at startup
    print("[SERVER] Initializing MedLen Pipeline (loading caches)...")
    pipeline_instance = MedLenPipeline()
    print("[SERVER] Pipeline ready.")
    
    yield
    # Cleanup if needed

app = FastAPI(title="MedLen OCR API", lifespan=lifespan)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static mounts
# Static mounts
INPUT_DIR = Path(os.getenv("INPUT_DIR", BASE_DIR / "database" / "input"))
OUTPUT_DIR = Path(os.getenv("FINAL_OUTPUT_DIR", BASE_DIR / "database" / "output"))
# MID_OCR_DIR might be needed if intermediate images are shown, but for now let's stick to .env output
MID_OCR_DIR = Path(os.getenv("OUTPUT_DIR", BASE_DIR / "database" / "mid_ocr"))
MID_IMG_DIR = Path(os.getenv("MID_IMG_DIR", BASE_DIR / "database" / "mid_img"))

if not INPUT_DIR.exists(): INPUT_DIR.mkdir(parents=True, exist_ok=True)
if not OUTPUT_DIR.exists(): OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
if not MID_OCR_DIR.exists(): MID_OCR_DIR.mkdir(parents=True, exist_ok=True)
if not MID_IMG_DIR.exists(): MID_IMG_DIR.mkdir(parents=True, exist_ok=True)

app.mount("/outputs", StaticFiles(directory=str(OUTPUT_DIR)), name="outputs")
app.mount("/mid_ocr", StaticFiles(directory=str(MID_OCR_DIR)), name="mid_ocr")
app.mount("/mid_img", StaticFiles(directory=str(MID_IMG_DIR)), name="mid_img")

class LogStream:
    def __init__(self):
        self.websockets: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.websockets.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.websockets.remove(websocket)

    async def broadcast(self, message: str):
        # Clean up message (remove ANSI codes if any, though usually not present in simple redirect unless colorama used)
        # Filter out spinner/progress chars that are just noise for the web log
        if any(c in message for c in ['|', '/', '-', '\\']) and len(message.strip()) < 5:
             # Basic heuristic to ignore spinner chars alone
             return

        for connection in self.websockets:
            try:
                await connection.send_text(message)
            except Exception:
                pass

log_manager = LogStream()

# Redirect stdout to websocket
class StdoutRedirector:
    def write(self, message):
        # Filter out carriage returns (spinners) for the log stream
        if message.startswith('\r') or '\r' in message:
             # We could parse this to update a status bar, but for now let's just ignore spinner updates to keep logs clean
             return
             
        if message.strip():
            asyncio.run_coroutine_threadsafe(log_manager.broadcast(message), loop)
        sys.__stdout__.write(message)

    def flush(self):
        sys.__stdout__.flush()



@app.websocket("/ws/logs")
async def websocket_endpoint(websocket: WebSocket):
    await log_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        log_manager.disconnect(websocket)

import re
import uuid

def sanitize_filename(filename: str) -> str:
    # 1. Separate extension
    name, ext = os.path.splitext(filename)
    
    # 2. Transliterate or simple regex remove non-alphanumeric
    # Simple strategy: preserve ascii, replace others with _
    # OR better: Keep it simple, just use UUID if it has special chars? 
    # Let's try to keep readable parts.
    
    # Normalizing unicode could rely on external libs like unidecode but we don't want extra deps if possible.
    # Let's stick to a safe regex: allowed [a-zA-Z0-9_\-\.]
    # If file has unicode, it might effectively become empty or underscores.
    
    # Better: just use a unique ID + safe extension to be 100% safe against OS encoding issues.
    # But user likes to see "Sinh hoa..." in results.
    
    # Let's trust that main.py pipeline handles original names if used, but for file storage we use safe names?
    # No, main.py uses file path.
    
    # Hybrid: cleaned name + uuid short
    clean_name = re.sub(r'[^a-zA-Z0-9_\-]', '_', name)
    clean_name = re.sub(r'_{2,}', '_', clean_name) # collapse underscores
    if len(clean_name) < 3:
        clean_name = "doc"
        
    return f"{clean_name}_{uuid.uuid4().hex[:8]}{ext}"


@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    if not INPUT_DIR.exists():
        INPUT_DIR.mkdir(parents=True)
    
    # Sanitize
    safe_filename = sanitize_filename(file.filename)
    
    file_location = INPUT_DIR / safe_filename
    with open(file_location, "wb+") as file_object:
        shutil.copyfileobj(file.file, file_object)
    
    # Return both so frontend knows what to use
    return {"filename": safe_filename, "location": str(file_location), "original_name": file.filename}

@app.post("/process/{filename}")
async def process_file(filename: str, background_tasks: BackgroundTasks):
    file_path = INPUT_DIR / filename
    if not file_path.exists():
        return {"error": "File not found"}

    # Run in background to not block
    background_tasks.add_task(run_pipeline, str(file_path))
    return {"status": "Processing started", "file": filename}

@app.get("/results/{filename}")
async def get_results(filename: str):
    """
    Returns a list of generated result files (JSON) for the given input filename.
    """
    base_name = Path(filename).stem
    # Expect output files like: {base_name}_*.json
    # We need to scan OUTPUT_DIR
    
    results = []
    if OUTPUT_DIR.exists():
        # Match pattern: base_name + any suffix + .json
        # Note: sanitize_filename might have changed characters in base_name, 
        # so ideally we search loosely or we need to know exact logic.
        # extraction.py uses: {base_filename}_{i+1}_{safe_name}.json or {base_filename}_{i+1}.json
        
        # Simple glob:
        for f in OUTPUT_DIR.glob(f"{base_name}*.json"):
            results.append({
                "filename": f.name,
                "url": f"/outputs/{f.name}",
                "modified": f.stat().st_mtime
            })
            
    return {"results": sorted(results, key=lambda x: x["filename"])}

def run_pipeline(file_path: str):
    global pipeline_instance
    
    # Use the pre-initialized pipeline instance (caches already loaded)
    old_stdout = sys.stdout
    sys.stdout = StdoutRedirector()
    
    try:
        if pipeline_instance is None:
            print("[WARN] Pipeline not initialized, creating new instance...")
            pipeline_instance = MedLenPipeline()
        pipeline_instance.run_file(file_path)
    except Exception as e:
        print(f"Error: {e}")
    finally:
        sys.stdout = old_stdout

if __name__ == "__main__":
    # Optional: Serve Frontend if built
    frontend_dist = BASE_DIR / "demo" / "frontend" / "out"
    if frontend_dist.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
        print("[INFO] Serving static frontend from demo/frontend/out")
    
    uvicorn.run(app, host="0.0.0.0", port=8000)
