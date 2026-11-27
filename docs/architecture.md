# DocMind architecture

## Components and boundaries

```mermaid
flowchart TB
  subgraph Client[Frontend: frontend/]
    UI[React application]
    LS[(Browser localStorage\nchat transcript and titles)]
    UI <--> LS
  end

  subgraph API[Backend: backend/app/]
    HTTP[FastAPI routes\nmain.py]
    CS[Conversation settings\nmode, document IDs, query progress]
    CSM[CSM memory service]
    ING[Processing coordinator]
    PARSE[Unstructured + PyMuPDF + PaddleOCR]
    UNIFIED[Unified elements\npage and source provenance]
    CHUNK[Parent/child chunking]
    EMB[SentenceTransformer]
    VEC[(ChromaDB persistent collection)]
    GRAPH[EACG graph store]
    HYB[Dense + BM25 + RRF]
    CBA[CBA context allocation]
    CDCR[CDCR conflict detection]
    AG[Agno response generator]
    OLLAMA[Ollama model]
    CSMJSON[(storage/conversation_memory)]
    FILES[(storage/uploads and processed)]
  end

  UI -->|HTTP /api| HTTP
  HTTP --> CS
  HTTP --> ING --> PARSE --> UNIFIED --> CHUNK --> EMB --> VEC
  CHUNK --> GRAPH
  PARSE --> FILES
  HTTP --> CSM --> CSMJSON
  HTTP --> HYB
  VEC --> HYB --> GRAPH --> CBA --> CDCR --> AG --> OLLAMA --> HTTP
```

`backend/app/main.py` is the API entry point and creates the FastAPI `app`. `backend/app/agents/docmind_agent.py` coordinates the query pipeline and response generation. The vector store initializes a persistent ChromaDB client and collection when the backend module is imported. The SentenceTransformer model and Ollama model wrapper are initialized lazily and reused by the process.

## Ingestion lifecycle

```mermaid
sequenceDiagram
  participant Browser
  participant API as FastAPI
  participant Parser as Parser / OCR
  participant Store as Local storage
  participant Embed as SentenceTransformer
  participant Chroma
  participant EACG as EACG graph
  Browser->>API: POST /api/documents/upload (multipart file)
  API->>Store: Save uploaded bytes and registry row
  Browser->>API: POST /api/documents/{id}/pipeline
  API->>Parser: Inspect, classify, extract native text/OCR
  Parser->>Store: Save unified document with element/page provenance
  API->>Store: Save parent/child chunks
  API->>Embed: Embed valid chunk text
  Embed->>Chroma: Index vectors and metadata
  API->>EACG: Extract entities and construct graph relationships
  API-->>Browser: Return processing summary
  Browser->>API: GET /api/documents (poll processing_stages)
```

The document registry is `storage/documents.json`. Uploaded originals are stored in `storage/uploads/`; extracted unified documents, pipeline output, chunks, and temporary OCR images are stored in `storage/processed/`. ChromaDB uses `storage/chroma/`, while the graph is JSON-backed under `storage/knowledge_graph/`.

Processing stages exposed in the registry are inspection, extraction, normalization, chunking, embedding, vector indexing, and EACG indexing. Failed stages store an error. The frontend polls the document list while the pipeline request is running; no percentage-based progress is invented.

## Query lifecycle

```mermaid
sequenceDiagram
  participant Browser
  participant API as POST /api/chat
  participant Scope as Conversation store
  participant CSM
  participant Retrieval as Chroma + BM25
  participant EACG
  participant CBA
  participant CDCR
  participant Agno
  participant Ollama
  Browser->>API: query, conversation_id, mode, document_ids
  API->>Scope: Validate IDs and persist mode/scope
  API->>CSM: Rewrite follow-up using conversation memory
  CSM-->>API: retrieval query and context used
  API->>Retrieval: Search only selected document IDs
  Retrieval-->>API: Fused candidate passages and stage timings
  API->>EACG: Expand matching graph entities within scope
  API->>CBA: Allocate concise evidence under token budget
  API->>CDCR: Detect conflicts in allocated evidence
  API->>Agno: Question, CSM context, CBA evidence, CDCR report, mode
  Agno->>Ollama: Generate grounded response when evidence exists
  Ollama-->>Agno: Model response
  Agno-->>API: Answer and source metadata
  API-->>Browser: Answer, citations, conflict/evidence counts, timings
```

The API persists the conversation mode, document IDs, and current query progress in `storage/conversations.json`. CSM turns are stored separately under `storage/conversation_memory/`. The transcript and display titles are stored in browser `localStorage`; they are not synchronized to the backend. There is no relational or document database for chat history.

## Conversation scope

`POST /api/chat`, `POST /api/query/pipeline`, and `POST /api/search` accept either a legacy `document_id` or a `document_ids` list. Chat requests without an explicit document list inherit the saved conversation scope; an explicit empty list remains empty. The API rejects unknown, failed, deleted, uploaded, processing, and indexing-failed documents. The orchestrator passes the scope into Chroma retrieval and graph expansion. EACG entity mentions are filtered to the same set. Deletion prunes the ID from persisted conversation settings.

The old direct processing route (`POST /api/documents/{id}/process`) remains for compatibility, while the frontend uses the unified `/pipeline` route. The CORS allowlist in `main.py` is limited to `http://localhost:5173` and `http://127.0.0.1:5173`.

## Important operating boundaries

- Inference runs through a local Ollama service; the backend does not call a cloud LLM API.
- The embedding model is downloaded on first use if it is not cached.
- PaddleOCR may need to download model assets the first time OCR runs.
- The API has no authentication or per-user authorization. The local CORS allowlist is not an access-control mechanism.
- Runtime data is intentionally kept outside the source repository and ignored by Git.
