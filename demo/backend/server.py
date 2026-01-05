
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

# Import the pipeline
from main import MedLenPipeline

# Global loop reference (hacky but works for simple script)
loop = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global loop
    loop = asyncio.get_event_loop()
    # sys.stdout = StdoutRedirector() # Caution: this might interfere with uvicorn logs if not careful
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

if not INPUT_DIR.exists(): INPUT_DIR.mkdir(parents=True, exist_ok=True)
if not OUTPUT_DIR.exists(): OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
if not MID_OCR_DIR.exists(): MID_OCR_DIR.mkdir(parents=True, exist_ok=True)

app.mount("/outputs", StaticFiles(directory=str(OUTPUT_DIR)), name="outputs")
app.mount("/mid_ocr", StaticFiles(directory=str(MID_OCR_DIR)), name="mid_ocr")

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

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    if not INPUT_DIR.exists():
        INPUT_DIR.mkdir(parents=True)
    
    file_location = INPUT_DIR / file.filename
    with open(file_location, "wb+") as file_object:
        shutil.copyfileobj(file.file, file_object)
    
    return {"filename": file.filename, "location": str(file_location)}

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
    # Capture stdout manually for this function scope or use global redirect
    # Ideally, modify MedLenPipeline to accept a logger callback
    # For now, let's just run it and hope our global redirect catches it
    # OR better: Read the log messages? 
    # Let's simple wrapper:
    
    # We force the redirector here locally during execution
    old_stdout = sys.stdout
    sys.stdout = StdoutRedirector()
    
    try:
        pipeline = MedLenPipeline()
        pipeline.run_file(file_path)
    except Exception as e:
        print(f"Error: {e}")
    finally:
        sys.stdout = old_stdout

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
