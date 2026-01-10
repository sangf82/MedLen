# MedLen: Medical Data Extraction Pipeline

## 1. Overview

MedLen is an advanced OCR and information extraction system designed to digitize medical lab reports. It converts raw images (JPG/HEIC) into structured, standardized JSON data by cross-referencing extracted text against a curated medical knowledge base (Workup List & Synonyms).

## 2. System Architecture

### Frontend

- **Tech Stack:** Next.js (React), Tailwind CSS.
- **Function:** Uploads images, polls for results, and visualizes the standardized `lab-test` data (Parameter, Result, Unit, Range).

### Backend

- **Tech Stack:** FastAPI (Python), Uvicorn.
- **Function:** Manages the OCR pipeline, serves static results, and handles file uploads.

## 3. Detailed Processing Workflow

The system is designed to transform unstructured pixels into structured medical data. Below is the step-by-step logic, specifically focusing on **Table Processing**, with the rationale for each decision.

### Workflow Visualization

```mermaid
graph TD
    A[Input Image] --> B[Phase 2: Preprocessing]
    B --> C[Phase 3: OCR Inference]
    
    subgraph "Phase 3: Table Extraction (Chandra/Qwen2-VL)"
        C --> C1[Structure Recognition]
        C1 --> C2[Cell Content Extraction]
        C2 --> C3[HTML Table Reconstruction]
    end
    
    C3 --> D[Phase 4: Row-by-Row Validation]
    
    subgraph "Phase 4: Intelligent Extraction (The Brain)"
        D --> D1{Is Header/Junk?}
        D1 -- Yes --> X[Discard Row]
        D1 -- No --> D2[Normalize Parameter Text]
        
        D2 --> E{Look up in Knowledge Base?}
        E -- Direct Match --> F[Valid Row: KEEP]
        E -- No Match --> G[Semantic Embedding Check]
        
        subgraph "Semantic Validation"
            G --> G1[Embed Parameter Text]
            G1 --> G2[Calculate Cosine Similarity with Workup Key Embeddings]
            G2 --> G3{Score >= 0.92?}
            G3 -- Yes --> F
            G3 -- No (e.g. 0.91) --> X
        end
    end
    
    F --> H[Extract Result/Unit/Range]
    H --> I[Append to Final JSON]
```

### Phase 2: Image Preprocessing (The "Cleanup")

**Step:** Resize image to optimal dimensions (e.g., max 1280px edge) and potentially enhance contrast.

- **Why?** Large medical scans (A4) can obscure details if downscaled poorly, while extremely high-res images slow down the OCR model. 1280px is the "sweet spot" for the Qwen2-VL architecture to recognize small text without hallucinating.

### Phase 3: OCR Inference (The "Scanner")

**Technology:** **Chandra** (based on Qwen2-VL), running as a GGUF model via `llama.cpp`.

This is **NOT** traditional OCR (like Tesseract). It is a **Vision-Language Model (VLM)**.

#### 1. How it works (VLM Architecture)
Traditional OCR works in a pipeline (Identify Boxes -> Read Text -> Guess Layout). Chandra works like a human reading a page:
-   **Vision Encoder:** Takes the entire page as a single image and converts it into "Visual Embeddings" (similar to how ChatGPT processes text tokens, but for pixels).
-   **Language Decoder (LLM):** Projects these visual embeddings into the language space and *generates* the text token-by-token.
-   **Structured Generation:** Crucially, it is trained to output **HTML or Markdown tags** directly. It doesn't just see "words"; it sees "cells" and "rows".

#### 2. Why "Full-Page Decoding" Matters
Because it sees the whole page at once (Global Attention):
-   **Tables:** It understands that "Result" is in Column 3 not because of XY coordinates, but because it textually aligns with the header. It outputs `<table><tr><td>...</td></tr></table>` naturally.
-   **Complex Layouts:** It stays robust against skewed scans or multi-column layouts that break heuristic-based OCR.

#### 3. Why GGUF Format?
We use the **GGUF** (GPT-Generated Unified Format) version of Chandra/Qwen2-VL-7B.
-   **Quantization:** Compresses the 9B/7B parameter model from ~16GB (fp16) to ~4-6GB (Q4_K_M).
-   **Consumer Hardware:** Enables running this SOTA model locally on consumer GPUs (RTX 3060/4060) or even pure CPU (via `llama.cpp` optimization).
-   **Privacy & Speed:** No cloud API calls. Complete data privacy (HIPAA compliance friendly) and low latency after model loading.

### Phase 4: Mapping & Validation (The "Filter")

This is the most critical phase where "Dumb OCR" becomes "Smart Data". We process every detected row individually.

**Step 1: Heuristic Header Skipping**  
We first check if the row is purely metadata (e.g., "Tên chỉ định", "Kết quả", "Số phiếu", "Diễn giải").

- **Why?** These rows contain no patient health data. Hard-coding a skip list for common headers is **O(1)** (instant) and prevents expensive AI calls for obvious noise.

**Step 2: Knowledge Base Lookup (The "fast path")**  
We check the parameter Name against our locally indexed `WorkupLookup` (merged from Synonym & Workup CSVs).

- **Logic:**
    1. **Exact Match:** Does "WBC" match "WBC"?
    2. **Parentheses Cleaning:** Does "PT (sec)" match "PT"?
    3. **Substring Match:** Is "Bạch cầu" inside "Số lượng bạch cầu"?
- **Why?** 80-90% of terms will match known synonyms. This is extremely fast (millisec) and 100% accurate for standard terms.

**Step 3: Semantic Embedding Check (The "smart fallback")**  
If the term is **unknown** (e.g., a typo like "Troponin T hs[Mẫu]" or a non-standard abbreviation), we use **Gemini Embeddings**.

- **Logic:**
    1. Convert the specific text ("Troponin T hs[Mẫu]") into a vector (768 dimensions).
    2. Compare it against the pre-calculated vectors of all ~1700 Official Workup Tests.
    3. **Threshold Enforcement (0.92):**
        - If Similarity > 0.92: It is a valid medical test (just messy). **KEEP IT**.
        - If Similarity < 0.92: It is likely administrative noise (e.g., "Số phiếu" ~ 0.91) or unrelated text. **DISCARD IT**.
- **Why?** This handles the "Long Tail" of messy real-world data without human intervention, while the high threshold prevents hallucinations (accepting garbage as data).
- **Optimization:** We verify the embedding against a **Cached Store** (`embeddings_store.pkl`). This ensures the app learns (caches) once and runs instantly next time.

### Phase 5: Structured Output

**Step:** Construct the final JSON object using the **Original OCR Text** for the parameter name.

- **Why?** While we mapped the term to a "Canonical Key" to validate it, we extract the *original* text ("Định lượng Glucose") rather than replacing it ("Glucose Máu"). This ensures the digital record is faithful to the original paper report, which is crucial for medical audit trails.

## 4. Performance Optimizations

### Dual-Layer Caching

The system implements aggressive caching to minimize repeated computation:

1. **Lookup Index Cache** (`lookup_index_cache.pkl`)
   - Caches the entire WorkupLookup index (2390 keys, synonym mappings, DataFrames)
   - **First run**: ~20 seconds (CSV parsing + O(n×m) synonym matching)
   - **Cached runs**: ~0.3 seconds (**62x faster**)
   - Auto-invalidates when source CSVs are modified

2. **Embeddings Cache** (`embeddings_store.pkl`)
   - Caches 1668 pre-computed embedding vectors (768D each)
   - Eliminates expensive Gemini API calls on subsequent runs
   - Incrementally updates when new workup keys are added

### Why This Matters
- **Cold Start**: First pipeline run takes ~25-30s (building indexes + embeddings)
- **Warm Start**: Subsequent runs complete indexing/lookup phase in <1 second
- **Per-Image Processing**: With caches warm, only OCR time dominates (~15-30s depending on image)

## 5. Key Innovations

- **Hybrid Search:** Combines fast heuristic text search with deep semantic AI search.
- **Auto-Correction:** Embeddings automatically handle slight OCR typos or unexpected labeling variations.
- **Noise Filtering:** Effectively distinguishes between "Medical Data" and "Form Metadata" (headers, timestamps, administrative codes) without complex rule-hardcoding.
- **Scalability:** New synonyms or tests can be added to CSVs and are immediately integrated into the lookup/embedding index.
- **Dynamic Column Detection:** Automatically detects table column structure from headers, handling varying Vietnamese diacritics.
