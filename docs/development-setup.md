# Development setup

These instructions match the current local-development implementation. They do not set up a hosted, authenticated service.

## Prerequisites

- Windows 10/11 and PowerShell, or an equivalent shell.
- Python 3.12. The backend requirements are pinned to versions installed in the project’s Python 3.12 environment.
- Node.js 18 or newer and npm.
- Ollama installed and running locally.
- Internet access for initial package/model downloads. PaddleOCR may also download OCR model assets on first OCR use.

## Backend

From the project root in PowerShell:

```powershell
Copy-Item .env.example .env
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

`requirements.txt` delegates to the pinned backend manifest at `backend/requirements.txt`. Install an Ollama model matching `DOCMIND_LLM_MODEL` (the example defaults to `llama3.2:3b`):

```powershell
ollama pull llama3.2:3b
```

Ollama should be running at `OLLAMA_HOST` (default `http://localhost:11434`). Start the API from the backend directory so the Python import path is correct:

```powershell
Set-Location backend
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/api/health` and open the interactive API docs at `http://127.0.0.1:8000/docs`.

The backend loads an optional project-root `.env` from `backend/app/services/llm_service.py`. Process environment variables take precedence over values in that file.

## Frontend

Open a second PowerShell terminal:

```powershell
Set-Location frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

Vite serves the UI at `http://127.0.0.1:5173`. `VITE_API_URL` defaults to `http://127.0.0.1:8000/api`. Vite reads `.env.local` from the frontend directory; restart Vite after changing it.

For a production build:

```powershell
npm run build
npm run preview
```

## Environment variables

| Variable | Used by | Default | Purpose |
| --- | --- | --- | --- |
| `OLLAMA_HOST` | Backend | `http://localhost:11434` | Base address of the local Ollama server. |
| `DOCMIND_LLM_MODEL` | Backend | `llama3.2:3b` | Ollama model ID used by Agno. |
| `VITE_API_URL` | Frontend | `http://127.0.0.1:8000/api` | API base URL used by browser requests. |

There are no required API keys. Never commit `.env` or `.env.local`. The example files contain safe local values.

## Runtime data and resets

The application creates `storage/` data at runtime:

- `documents.json`: local document registry.
- `uploads/`: uploaded originals.
- `processed/`: extracted elements, unified records, chunks, and OCR temporary images.
- `chroma/`: ChromaDB database and indexes.
- `knowledge_graph/`: EACG graph JSON.
- `conversation_memory/`: CSM turn memory.
- `conversations.json`: conversation mode, selected document IDs, and current query progress.

All of `storage/` is ignored by Git because it can contain private documents and generated indexes. Removing it resets local data and is destructive; back up any files you need before doing so. The chat transcript and titles are in browser local storage and are not cleared by deleting backend storage.

## Verification

From the project root:

```powershell
python -m compileall -q backend/app
```

Then verify frontend dependencies and bundle:

```powershell
Set-Location frontend
npm ci
npm run build
```

No automated Python test runner is currently configured in the repository. `backend/test_inputs/` contains parser/OCR fixtures, not a runnable test suite.

## Troubleshooting

### PowerShell cannot activate the virtual environment

For the current shell only, use `Set-ExecutionPolicy -Scope Process Bypass`, then activate again. Or run the interpreter directly as `backend\.venv\Scripts\python.exe` without activation.

### The frontend says the API is offline

Confirm Uvicorn is listening on port 8000 and `/api/health` responds. Check that `frontend/.env.local` points at the API base with the `/api` suffix. The backend CORS allowlist currently covers only the two local Vite origins on port 5173.

### Ollama reports a missing model or connection error

Start Ollama, confirm `OLLAMA_HOST`, and pull the configured model with `ollama pull <model-id>`. Restart the backend after changing `.env`.

### First query or first embedding is slow

The embedding model is fetched and loaded lazily. The first OCR operation can also initialize/download PaddleOCR assets. Later calls reuse the process-level model instances.

### A document is not selectable

Only documents that completed indexing can be attached to a conversation. Inspect `GET /api/documents` for its `status`, `processing_stages`, and `processing_error`. Re-run the `/pipeline` endpoint after correcting a failed input or dependency.

### Scanned PDF text is missing

Check the document’s extraction and OCR stage status. Text-based extraction and OCR can produce different coverage; review extracted elements with the document elements endpoint before relying on an answer.
