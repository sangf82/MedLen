# Common Deployment Issues & Troubleshooting

This document outlines potential issues you might encounter when deploying the MedLen pipeline and how to resolve them.

## 1. Docker & OCR Server Issues

### Issue: "OCR Server not found" or Connection Refused

- **Symptoms**: The backend logs show `[FAIL] Server failed to start` or `ConnectionRefusedError` when calling port 8204.
- **Possible Causes**:
  - Docker Desktop is not running.
  - Port 8204 is occupied by another process.
  - The `chandra-gguf` container crashed due to GPU memory issues.
- **Fix**:
  1. Open Docker Desktop.
  2. Run `docker ps -a` to see container status.
  3. Check logs: `docker logs chandra_gguf`.
  4. If GPU VRAM is full, edit `.env` and lower `GPU_MEMORY_UTILIZATION` (e.g., to 0.7).

### Issue: "CUDA driver version is insufficient"

- **Cause**: Your NVIDIA drivers are too old for the Docker container's CUDA version (usually 12.x).
- **Fix**: Update your NVIDIA GPU drivers to the latest version.

## 2. API & Model Issues

### Issue: "Model not found" or Hash Mismatch

- **Symptoms**: `setup_models.py` keeps trying to download models, or `llama.cpp` exits with "failed to load model".
- **Fix**:
  - Delete the corrupt `.gguf` file in `models/` and re-run.
  - Ensure you have enough disk space (>6GB per model).

### Issue: "Gemini API Key Missing"

- **Symptoms**: Phase 6 (Extraction) fails with `google.genai.errors.ClientError` or similar.
- **Fix**:
  - You **must** have a `GEMINI_API_KEY` in your `.env` file for semantic matching (Workup lookup) to work.
  - If you don't have one, the pipeline will fail at the "Intelligent Extraction" step.

## 3. Frontend & Build Issues

### Issue: "Connection failed" in Frontend

- **Cause**: The frontend (browser) cannot reach the backend at `http://localhost:8000`.
- **Fix**:
  - Ensure the backend (`uv run python demo/backend/server.py`) is running.
  - Check browser console (F12) for CORS errors.
  - If running on a remote server/LAN, update `.env.local` (frontend) to use the server's IP instead of `localhost`, then rebuild.

### Issue: `npm run build` fails (Next.js)

- **Symptoms**: Error regarding `Image Optimization` or `commands not found`.
- **Fix**:
  - Ensure `output: 'export'` and `images: { unoptimized: true }` are in `next.config.ts` (we added this, but verify).
  - Ensure you ran `npm install` first.

## 4. Path & File Issues

### Issue: "File not found" errors for internal modules

- **Symptoms**: `ModuleNotFoundError: No module named 'utils'` while running `server.py`.
- **Cause**: The working directory wasn't set correctly.
- **Fix**: Ensure you run the server from the **Project Root**:

  ```powershell
  # CORRECT
  uv run python demo/backend/server.py
  
  # WRONG
  cd demo/backend
  uv run python server.py
  ```

### Issue: De-identified images not showing

- **Cause**: The pipeline saves them to `database/mid_img`, but the frontend might be looking for a slightly different URL path or the static mount in `server.py` is misconfigured.
- **Fix**: Verify `server.py` mounts `/mid_img` to the correct `database/mid_img` absolute path.
