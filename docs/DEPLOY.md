# Deployment Guide

This guide explains how to deploy the full **MedLen** stack (Backend + Frontend).

## 1. Backend Setup

The backend handles OCR, de-identification, and API serving.

1. **Dependencies**:

    ```powershell
    uv sync
    ```

2. **Environment**:

    Ensure `.env` is configured (see `REPRODUCE.md`).

3. **Docker (OCR Server)**:
    Make sure the OCR server is running or allows `main.py` to start it:

    ```powershell
    docker-compose up -d
    ```

## 2. Frontend Build (Optional but Recommended)

To serve the frontend *from* the backend (single-port deployment), build the Next.js app as a static site.

1. **Install & Build**:

    ```powershell
    cd demo/frontend
    npm install
    npm run build
    ```

    *This creates a `demo/frontend/out` directory.*

## 3. Running the Full Stack

Run the backend server. It will automatically detect the frontend build and serve it at `http://localhost:8000`.

```powershell
# Run from Project Root
uv run python demo/backend/server.py
```

- **App**: Open [http://localhost:8000](http://localhost:8000)
- **API Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Logs**: WebSocket logs are available in the app.

## 4. Development Mode (Separate)

If you ignore Step 2, you can run the frontend separately for hot-reloading:

```powershell
# Terminal 1 (Backend)
uv run python demo/backend/server.py

# Terminal 2 (Frontend)
cd demo/frontend
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).
