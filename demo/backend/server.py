
import sys
import os
import shutil
import asyncio
import threading
from pathlib import Path
from typing import List
from contextlib import asynccontextmanager

import json
from fastapi import FastAPI, BackgroundTasks, WebSocket, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.websockets import WebSocketDisconnect
from pydantic import BaseModel
import uvicorn
from loguru import logger
from dotenv import load_dotenv
from google import genai
from google.genai import types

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
processing_status = {}   # {filename: {"status": str, "error": str}}
processing_step = {}     # {filename: {"step": int, "phase": str, "deid_ready": bool}}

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
INPUT_DIR = Path(os.getenv("INPUT_DIR", BASE_DIR / "database" / "input"))
OUTPUT_DIR = Path(os.getenv("FINAL_OUTPUT_DIR", BASE_DIR / "database" / "output"))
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
        # Filter out spinner/progress chars that are just noise for the web log
        if any(c in message for c in ['|', '/', '-', '\\']) and len(message.strip()) < 5:
             return

        for connection in self.websockets:
            try:
                await connection.send_text(message)
            except Exception:
                pass

log_manager = LogStream()

# Redirect stdout to websocket
# Redirect stdout to websocket
class StdoutRedirector:
    def write(self, message):
        # Allow Windows newlines (\r\n) but filter out pure progress bar updates (lines starting with \r without \n)
        if message.startswith('\r') and '\n' not in message:
             return
             
        if message.strip():
            # Clean message for websocket (remove \r for cleaner frontend display)
            clean_msg = message.replace('\r', '')
            asyncio.run_coroutine_threadsafe(log_manager.broadcast(clean_msg), loop)
            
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
    processing_status[filename] = {"status": "processing", "error": None}
    processing_step[filename] = {"step": 0, "phase": "pending", "deid_ready": False}
    background_tasks.add_task(run_pipeline, filename, str(file_path))
    return {"status": "Processing started", "file": filename}

@app.get("/status/{filename}")
async def get_status(filename: str):
    """Returns the current status and step of the processing for a given filename."""
    status = processing_status.get(filename, {"status": "unknown", "error": None})
    step = processing_step.get(filename, {"step": 0, "phase": "pending", "deid_ready": False})
    
    # Check if deid image exists
    base_name = Path(filename).stem
    deid_path = MID_IMG_DIR / f"{base_name}_deid.jpg"
    step["deid_ready"] = deid_path.exists()
    
    return {**status, **step}

@app.get("/verify/{filename}")
async def verify_file(filename: str, type: str = "output"):
    """
    Check if a specific file exists in the backend.
    type: 'input', 'mid', 'output'
    """
    if type == "output":
         path = OUTPUT_DIR / filename
    elif type == "mid":
         path = MID_IMG_DIR / filename
    else:
         path = INPUT_DIR / filename
         
    return {"exists": path.exists(), "path": str(path), "filename": filename}

@app.get("/results/{filename}")
async def get_results(filename: str):
    """
    Returns a list of generated result files (JSON) for the given input filename.
    """
    base_name = Path(filename).stem
    logger.info(f"[DEBUG] Searching for results for: {filename} (base: {base_name}) in {OUTPUT_DIR}")
    
    results = []
    if OUTPUT_DIR.exists():
        # Match pattern: base_name + any suffix + .json
        pattern = f"{base_name}*.json"
        found_files = list(OUTPUT_DIR.glob(pattern))
        logger.info(f"[DEBUG] Found {len(found_files)} files: {[f.name for f in found_files]}")
        
        for f in found_files:
            results.append({
                "filename": f.name,
                "url": f"/outputs/{f.name}",
                "modified": f.stat().st_mtime
            })
    else:
        logger.warning(f"[DEBUG] OUTPUT_DIR does not exist: {OUTPUT_DIR}")
            
    return {"results": sorted(results, key=lambda x: x["filename"])}

@app.get("/summarize/{filename}")
async def summarize_results(filename: str):
    """
    Generate a summary of medical results using Gemini.
    """
    print(f"\r[STEP] AI Summarization: Starting for {filename}...")
    asyncio.run_coroutine_threadsafe(log_manager.broadcast(f"[STEP] AI Summarization: Starting..."), loop)

    # 1. Look for the extracted JSON file
    base_name = Path(filename).stem
    json_path = OUTPUT_DIR / f"{base_name}_extracted.json"
    
    if not json_path.exists():
        msg = "[WARN] AI Summary: Extracted data file not found."
        print(f"\r{msg}")
        asyncio.run_coroutine_threadsafe(log_manager.broadcast(msg), loop)
        return {"error": "Extracted data not found for summarization"}
    
    try:
        # 2. Load the data
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        lab_tests = data.get("lab-test", [])
        if not lab_tests:
            print("\r[INFO] AI Summary: No lab tests found.")
            return {"summary": "No specific lab tests found to summarize."}
        
        # 3. Initialize Gemini
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            return {"error": "GEMINI_API_KEY not configured on server"}
            
        client = genai.Client(api_key=api_key)
        
        # 4. Generate Summary
        prompt = f"""
        Đóng vai trò là trợ lý dữ liệu y tế. Hãy phân tích bảng dữ liệu được cung cấp và viết một đoạn tóm tắt chi tiết về nội dung và cấu trúc của bảng xét nghiệm này.

        Yêu cầu thực hiện:
        1. Xác định loại xét nghiệm tổng quát (ví dụ: Huyết học, Sinh hóa, Vi sinh, hay Xét nghiệm tổng quát).
        2. Liệt kê chi tiết các nhóm chỉ số chuyên môn có trong bảng (ví dụ: Bảng này bao gồm các nhóm chỉ số về chức năng gan, chức năng thận, bộ mỡ máu, điện giải đồ, hoặc công thức máu...).
        3. Mô tả các trường thông tin (cột) cấu thành nên bảng (ví dụ: Bảng chứa các cột thông tin gồm Tên chỉ số, Kết quả đo được, Đơn vị tính, và Khoảng tham chiếu/Trị số bình thường).
        4. Ghi nhận thông tin hành chính (Tên bệnh nhân, Ngày lấy mẫu, Nơi gửi mẫu) nếu dữ liệu có hiển thị.
        5. QUAN TRỌNG: Chỉ tóm tắt về loại hình xét nghiệm và cấu trúc dữ liệu. KHÔNG liệt kê các giá trị kết quả cụ thể (con số) và KHÔNG đưa ra đánh giá bệnh lý.
        6. Định dạng đầu ra: Chỉ sử dụng văn bản thường (plain text), viết thành đoạn văn mạch lạc, không sử dụng định dạng Markdown (không in đậm, không gạch đầu dòng).

        Dữ liệu đầu vào:
        {json.dumps(lab_tests, ensure_ascii=False, indent=2)}
        """
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            config=types.GenerateContentConfig(
                system_instruction="You are a professional medical assistant specialized in lab result interpretation. Provide clear, empathetic, and accurate summaries of medical data."
            ),
            contents=prompt
        )
        
        summary_text = response.text
        
        # 5. Save Summary to database/output
        try:
            summary_path = OUTPUT_DIR / f"{base_name}_summary.txt"
            summary_path.write_text(summary_text, encoding="utf-8")
            logger.info(f"[DEBUG] Summary saved to {summary_path}")
        except Exception as se:
            logger.error(f"Failed to save summary file: {se}")

        msg = "[DONE] AI Summarization complete."
        print(f"\r{msg}")
        asyncio.run_coroutine_threadsafe(log_manager.broadcast(msg), loop)

        return {"summary": summary_text}
        
    except Exception as e:
        logger.error(f"Summarization error: {e}")
        print(f"\r[FAIL] AI Summary Error: {e}")
        return {"error": str(e)}

def run_pipeline(filename: str, file_path: str):
    global pipeline_instance, processing_step
    
    # Initialize step tracking
    processing_step[filename] = {"step": 1, "phase": "upload", "deid_ready": False}
    
    # Use the pre-initialized pipeline instance (caches already loaded)
    old_stdout = sys.stdout
    
    # Custom redirector that also tracks steps
    class StepTrackingRedirector(StdoutRedirector):
        def write(self, message):
            # Track steps based on log messages
            if "Phase 2" in message:
                processing_step[filename] = {"step": 2, "phase": "preprocessing", "deid_ready": False}
            elif "Phase 3" in message:
                processing_step[filename] = {"step": 3, "phase": "deidentification", "deid_ready": False}
            elif "Saved de-identified image" in message:
                processing_step[filename]["deid_ready"] = True
            elif "Phase 4" in message:
                processing_step[filename] = {"step": 4, "phase": "ocr", "deid_ready": True}
            elif "Phase 5" in message:
                processing_step[filename] = {"step": 5, "phase": "formatting", "deid_ready": True}
            elif "Phase 6" in message:
                processing_step[filename] = {"step": 6, "phase": "extraction", "deid_ready": True}
            elif "[DONE]" in message:
                processing_step[filename] = {"step": 7, "phase": "completed", "deid_ready": True}
            super().write(message)
    
    sys.stdout = StepTrackingRedirector()
    
    try:
        if pipeline_instance is None:
            print("[WARN] Pipeline not initialized, creating new instance...")
            pipeline_instance = MedLenPipeline()
        
        success = pipeline_instance.run_file(file_path)
        if success:
            processing_status[filename] = {"status": "completed", "error": None}
            processing_step[filename] = {"step": 7, "phase": "completed", "deid_ready": True}
        else:
            # The pipeline already prints [FAIL] which is caught by the frontend logs
            # but we also update the status object for polling
            msg = "Pipeline execution failed or was stopped (e.g., De-ID failure)."
            processing_status[filename] = {"status": "failed", "error": msg}
            
    except Exception as e:
        logger.error(f"Pipeline error for {filename}: {e}")
        print(f"[FAIL] Server Error: {e}")
        processing_status[filename] = {"status": "failed", "error": str(e)}
    finally:
        sys.stdout = old_stdout

if __name__ == "__main__":
    # Optional: Serve Frontend if built
    frontend_dist = BASE_DIR / "demo" / "frontend" / "out"
    if frontend_dist.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
        print("[INFO] Serving static frontend from demo/frontend/out")
    
    uvicorn.run(app, host="0.0.0.0", port=8000)
