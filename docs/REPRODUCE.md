# MedLen Reproduction Guide

This guide provides step-by-step instructions to set up and reproduce the MedLen Medical OCR pipeline environment.

## 1. System Requirements

- **OS**: Windows (tested), Linux, or macOS.
- **Hardware**: NVIDIA GPU with CUDA support is highly recommended for the OCR server.
- **Software**:
  - [Python 3.12+](https://www.python.org/downloads/)
  - [uv](https://github.com/astral-sh/uv) (for dependency management)
  - [Docker Desktop](https://www.docker.com/products/docker-desktop/) (must be running)
  - [Git](https://git-scm.com/)

## 2. Installation

1.  **Clone the Repository**:
    ```powershell
    git clone <repository-url>
    cd MedLen
    ```

2.  **Install Dependencies**:
    MedLen uses `uv` for fast dependency management.
    ```powershell
    uv sync
    ```
    This will create a `.venv` virtual environment and install all packages specified in `pyproject.toml`.

## 3. Configuration

1.  **Environment Variables**:
    Copy the example configuration file:
    ```powershell
    cp .env.example .env
    ```

2.  **Edit `.env`**:
    Open `.env` and configure the following:
    - **OCR Server**: `LLAMA_API_BASE` (default: `http://localhost:8204`) matches the `docker-compose.yml` port.
    - **Models**: `MODELS_DIR` (default: `models`) where GGUF files will be stored.
    - **Gemini API** (CRITICAL): The `utils/extractor.py` uses Google's Gemini for semantic matching. You **MUST** add a valid API key if you plan to use the structured extraction features.
      ```env
      GEMINI_API_KEY=your_actual_api_key_here
      ```
      *Note: The `.env.example` might not explicitly list `GEMINI_API_KEY`, but it is referenced in `utils/extractor.py`.*

## 4. Model & Server Setup

The pipeline relies on a local `llama.cpp` server running in Docker to serve the Chandra-GGUF model.

### Automatic Setup
The `main.py` script attempts to:
1.  Download model weights (`Chandra-OCR-Q4_K_M.gguf`, `mmproj-F16.gguf`) if missing.
2.  Start the Docker container (`docker-compose up -d`).

### Manual Setup (Recommended for Debugging)
If the automatic setup fails, perform these steps manually:

1.  **Download Models**:
    ```powershell
    uv run python utils/setup_models.py
    ```
    Verify that `models/` contains `.gguf` files.

2.  **Start Docker Server**:
    ```powershell
    docker-compose up -d
    ```
    
3.  **Verify Server Health**:
    Run a curl command or check Docker logs to ensure the server is listening on port 8204 (mapped to 8080 internal).
    ```powershell
    curl http://localhost:8204/health
    ```
    Expected output: `{"status":"ok"}` (or similar JSON).

## 5. Usage

### Batch Processing (Default)
Process all images in `database/input/`.
```powershell
uv run python main.py
```
- **Input**: Place images (JPG, PNG, HEIC) in `database/input/`.
- **Output**:
  - Intermediate OCR: `database/mid_ocr/` (HTML, MD)
  - Preprocessed Images: `database/mid_img/`
  - Final JSON/Report: `database/output/`

### Single File Processing
```powershell
uv run python main.py --file "database/input/sample.jpg"
```

### De-identification Note
The pipeline includes a de-identification step (`Phase 3`) that attempts to redact PII. This relies on `demo/backend/de-identification` modules. Ensure this directory structure is intact.

## 6. Troubleshooting

- **"OCR Server not found"**:
  - Ensure Docker Desktop is running.
  - Check `docker-compose logs` to see if the model loaded correctly.
  - Verify port 8204 is not blocked.

- **Import Errors**:
  - If you see errors related to `demo.backend...`, ensure the `demo/` folder exists and has not been moved. The path resolution in `main.py` is relative to the project root.

- **Extraction Failures**:
  - If `Phase 6` fails, check if `GEMINI_API_KEY` is set in your environment. The classifier needs it to embed synonyms.
