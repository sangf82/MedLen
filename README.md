# MedLen - Medical OCR Pipeline

**MedLen** is a professional, high-performance Optical Character Recognition (OCR) pipeline specifically designed for medical documents. It leverages the **Chandra-OCR** model via GGUF quantization to extract structured tables from laboratory results, prescriptions, and medical reports.

---

## 🚀 Key Features

- **Chandra GGUF Engine**: Uses high-performance quantized inference for accurate medical table extraction.
- **Intelligent Preprocessing**:
  - Automatic conversion of `HEIC`, `TIFF`, and `JPG` to optimized `PNG`.
  - Image enhancement for better OCR visibility (contrast/sharpness).
  - Smart resizing aligned to the model's patch sizes (multiples of 28).
- **Automated Orchestration**:
  - Automatically checks and downloads model weights from Hugging Face if missing.
  - Manages Docker environment (`docker-compose`) and ensures server health before processing.
- **Aesthetic CLI**: Minimal, professional terminal logging with dynamic spinners and detailed phase tracking.
- **Flexible Outputs**: Saves results in both clean **HTML** and readable **Markdown** formats.

---

## 🛠 Project Structure

```text
MedLen/
├── main.py              # Main Controller & CLI
├── docker-compose.yml   # Multi-GPU support (llama.cpp server)
├── .env                 # Centralized configuration
├── utils/               # Internal modules
│   ├── ocr_client.py    # API & Health communication
│   ├── resize.py        # Image enhancement & resizing logic
│   ├── converter.py     # Multi-format image loader
│   ├── setup_models.py  # Model weight management
│   └── clean_cache.py   # Maintenance utility
├── database/            # Data storage
│   ├── input/           # Place raw images here
│   ├── mid_img/         # Preprocessed intermediate images
│   └── mid_ocr/         # Final OCR results (MD, HTML)
└── models/              # Model weights storage
```

---

## 📦 Prerequisites

- **Python**: 3.12+ (managed by [uv](https://github.com/astral-sh/uv))
- **Docker**: For running the Chandra-GGUF server
- **NVIDIA GPU**: Recommended for CUDA-accelerated inference

---

## ⚡ Quick Start

### 1. Initialization

Clone the repository and install dependencies using `uv`:

```powershell
uv sync
```

### 2. Configure Environment

Create a `.env` file (see `env.example`) to customize paths and model settings.

### 3. Run the Pipeline

The pipeline is designed to be fully automated. You don't need to manually start Docker or download models; `main.py` handles it for you.

**Batch Mode (Process all files in `database/input/`):**

```powershell
uv run python main.py
```

**Single File Mode:**

```powershell
uv run python main.py --file "path/to/your/image.jpg"
```

**Limited Batch:**

```powershell
uv run python main.py --limit 5
```

---

## 📄 Output Formats

Every processed image generates two files in `database/mid_ocr/`:

1. **`.html`**: Full structured table as raw HTML, preserving complex layouts.
2. **`.md`**: Cleaned Markdown representation for easy reading and LLM consumption.

---

## 🧼 Maintenance

To keep the workspace clean from temporary Python files:

```powershell
uv run python utils/clean_cache.py
```

---

## ⚖️ License

Internal Project - All rights reserved.
