# DocMind

**Your documents. One intelligent conversation.** DocMind is a local-first, context-aware retrieval-augmented generation (RAG) application for asking grounded questions across multiple documents. It extracts searchable evidence, combines dense and lexical retrieval, tracks cross-document relationships and conflicts, and returns answers with filename and page citations.

## Why DocMind

Document collections often repeat, qualify, or contradict one another. A basic chatbot can miss those relationships or produce claims that are difficult to verify. DocMind keeps retrieval and evidence selection in an explicit pipeline, scopes every conversation to its selected documents, and exposes source provenance and processing diagnostics alongside the answer.

## Features

- Upload PDF, DOCX, and TXT documents and inspect their actual processing stages.
- Search with SentenceTransformer dense embeddings and BM25 lexical retrieval fused by reciprocal rank fusion.
- Preserve document IDs, filenames, pages, element IDs, and source spans through extraction and chunking.
- Use four research modules: CSM query rewriting, EACG graph expansion, CBA evidence allocation, and CDCR conflict detection.
- Choose Legal, Academic, or General answer framing for each conversation.
- Persist conversation mode, document scope, and live query progress on the backend; keep the rendered chat transcript in browser local storage.
- See stage timings, evidence counts, conflicts, and clickable source references.
- Run inference through a local Ollama model. The SentenceTransformer and Ollama clients are reused within the backend process.

## Architecture

```mermaid
flowchart LR
  U[Browser: React + Vite] -->|REST /api| F[FastAPI]
  F --> C[Conversation scope and mode store]
  F --> I[Ingestion pipeline]
  I --> P[Parsing and OCR]
  P --> N[Unified evidence and provenance]
  N --> K[Chunking]
  K --> E[SentenceTransformer embeddings]
  E --> V[(ChromaDB)]
  K --> G[EACG knowledge graph]
  F --> Q[CSM query rewriting]
  Q --> R[Dense + BM25 hybrid retrieval]
  V --> R
  R --> X[EACG expansion]
  X --> A[CBA context allocation]
  A --> D[CDCR conflict detection]
  D --> AG[Agno response agent]
  AG --> O[Local Ollama model]
  O --> F
  F --> U
```

The request lifecycle and storage boundaries are described in [docs/architecture.md](docs/architecture.md). Module behavior is covered in [docs/research-modules.md](docs/research-modules.md).

## Technology

| Area | Implementation |
| --- | --- |
| Frontend | React 18, Vite, lucide-react, CSS |
| API | FastAPI, Uvicorn |
| Parsing | Unstructured and PyMuPDF |
| OCR | PaddleOCR with image preprocessing |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector store | Persistent ChromaDB collection |
| Lexical search | In-process BM25 plus reciprocal rank fusion |
| Graph | JSON-backed EACG graph |
| Response generation | Agno agent using a local Ollama model |
| Conversation data | JSON backend records and CSM memory; transcript in browser local storage |

## Ingestion and question answering

Document ingestion inspects the file, classifies pages, extracts native text and OCR evidence where needed, normalizes evidence into a unified representation, chunks it, creates embeddings, indexes it in ChromaDB, and constructs EACG relationships. Processing status is stored per document and read by the UI; the UI does not invent percentages.

For a question, DocMind loads CSM context, rewrites follow-ups, runs dense and BM25 retrieval against only the conversation’s selected document IDs, expands scoped graph relationships, selects evidence under a context budget, checks the selected evidence for conflicts, and asks Agno to formulate the response. Agno receives the question, CSM context, allocated evidence, conflict report, and selected framing mode. It does not perform retrieval. When no evidence was allocated, the backend returns an insufficient-evidence response without making a model call.

## Research modules and modes

- **CSM — Conversational State Memory:** stores conversation turns and context in `storage/conversation_memory/`, then rewrites follow-up questions for retrieval.
- **EACG — Entity-Anchored Cross-Document Graph:** extracts entities and relationships during indexing and expands matching entities during retrieval. Expansion respects the conversation document scope.
- **CBA — Context-Budget Allocator:** ranks retrieved candidates and selects evidence for the configured token budget.
- **CDCR — Cross-Document Conflict Resolution:** detects conflicting claims in allocated evidence and supplies the conflict report to answer generation.

Legal mode emphasizes clauses and obligations when evidence supports them. Academic mode frames methods, findings, and limitations. General mode uses everyday language. Modes change interpretation and answer framing; they do not create separate retrieval systems. See [docs/research-modules.md](docs/research-modules.md).

## Conversation isolation and provenance

Every chat request includes a conversation ID. Its mode and selected document IDs are stored in `storage/conversations.json`. The API validates document IDs and passes the scope into retrieval and EACG. An explicit empty list means no documents are selected; it does not fall back to the whole library. Legacy `document_id` requests remain supported. Deleting a document also removes it from saved conversation scopes.

The browser stores message transcripts in `localStorage`; backend CSM memory is stored separately by conversation. This is a local development application and has no authentication or server-side multi-user access control. Do not expose it publicly with private documents without adding suitable identity, authorization, and deployment controls.

Answers cite the filenames and pages present in the allocated evidence. The source chips open extracted document elements for the cited page/element IDs. If no evidence or source metadata exists, the UI does not manufacture a citation.

## API overview

The complete route list is available from the FastAPI OpenAPI page at `http://127.0.0.1:8000/docs` while the backend is running.

| Method and route | Purpose |
| --- | --- |
| `GET /api/health` | Backend health and service timestamp. |
| `POST /api/documents/upload` | Upload a PDF, DOCX, or TXT file as multipart field `file` (25 MB maximum). |
| `GET /api/documents` | List library documents and processing status. |
| `POST /api/documents/{document_id}/process` | Legacy extraction route retained for compatibility. |
| `POST /api/documents/{document_id}/pipeline` | Run extraction, indexing, and graph construction; stage status is available through the document list. |
| `POST /api/documents/{document_id}/chunk`, `POST /api/documents/{document_id}/index` | Legacy/manual chunking and indexing routes. |
| `GET /api/documents/{document_id}/elements` | Return unified extracted elements for evidence inspection. |
| `DELETE /api/documents/{document_id}` | Delete a document and remove it from conversation scopes. |
| `PUT /api/conversations/{conversation_id}` | Persist `mode` and `document_ids`. |
| `GET /api/conversations/{conversation_id}` | Read saved scope, mode, and current query progress. |
| `POST /api/chat` | Run the full DocMind pipeline and response generation. |
| `POST /api/search` | Run hybrid search, optionally scoped by one or more document IDs. |
| `POST /api/query/pipeline` | Run the research pipeline without Agno response generation. |
| `POST /api/evidence/resolve` | Resolve a retrieved chunk to its source evidence. |
| `POST /api/documents/{document_id}/graph` | Explicitly build a document’s EACG graph. |
| `GET /api/graph/entities`, `POST /api/graph/expand`, `GET /api/graph/cross-document` | Inspect and expand graph data. |
| `POST /api/context/allocate`, `GET /api/conflicts` | Invoke CBA or CDCR independently. |
| `POST /api/conversation/memory/update`, `POST /api/conversation/rewrite`, `GET /api/conversation/{conversation_id}/memory` | Inspect or update CSM memory. |

`POST /api/chat` accepts `query`, `conversation_id`, optional `document_ids` (or legacy `document_id`), optional `mode` (`Legal`, `Academic`, or `General`), `token_budget`, and `candidate_count`. The response contains `result.answer`, `sources`, `evidence_count`, `conflict_count`, `pipeline`, and `diagnostics.timings_seconds`. Typical timing keys include embedding, dense retrieval, BM25, fusion, CSM, EACG, CBA, CDCR, LLM inference, and total API response.

## Requirements

- Windows 10/11 or a compatible development environment.
- Python 3.12 (the pinned backend dependencies were recorded from the project’s Python 3.12 environment).
- Node.js and npm (use `npm ci` with the committed frontend lockfile).
- [Ollama](https://ollama.com/) running locally with the configured model available.
- Internet access on first use to download the embedding model and, as needed, OCR assets and frontend Google Fonts.

The project uses no cloud LLM API key. `OLLAMA_HOST` and `DOCMIND_LLM_MODEL` configure local inference. `VITE_API_URL` optionally configures the frontend API base URL. See [docs/development-setup.md](docs/development-setup.md) for Windows PowerShell setup and troubleshooting.

## Quick start — Windows PowerShell

From the project root:

```powershell
Copy-Item .env.example .env
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
ollama pull llama3.2:3b
```

Start the backend in that terminal:

```powershell
Set-Location backend
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal, start the frontend:

```powershell
Set-Location frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

Open `http://127.0.0.1:5173`. The backend allows the Vite development origins `localhost:5173` and `127.0.0.1:5173`. See [docs/development-setup.md](docs/development-setup.md) for details.

## Verification

From the project root:

```powershell
python -m compileall -q backend/app
Set-Location frontend
npm ci
npm run build
```

The repository currently has sample files under `backend/test_inputs/`, but no automated Python test suite is configured. The frontend production build and Python compilation are the baseline checks.

## Contributing

1. Keep ingestion, retrieval, research modules, and response generation as separate responsibilities.
2. Preserve backend document-scope enforcement; frontend filtering alone is not sufficient.
3. Keep citations tied to returned evidence metadata and report real processing/query states.
4. Add or update tests for behavior changes, especially scope isolation, retrieval, and provenance.
5. Run the frontend build and Python compilation before opening a pull request.
6. Never commit `.env`, uploaded files, local storage data, model caches, or credentials.

## Future scope

- Add authentication and per-user authorization before any hosted multi-user deployment.
- Add an automated backend test suite for ingestion, conversation isolation, retrieval, and evidence citations.
- Add server-side transcript persistence and supported export/import for conversations.
- Add deployment guidance for managed inference and storage without weakening evidence scope or provenance.
