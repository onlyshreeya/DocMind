# DocMind — Domain-Aware Multi-Document RAG Assistant

Context-aware Retrieval-Augmented Generation platform for **legal**, **medical**, and **academic** document collections. Every answer is grounded in uploaded sources with paragraph-level citations and a confidence score.

## Why domain-specific?

Generic RAG treats every document the same way. DocMind treats domain as a first-class setting because legal, medical, and academic documents differ in:

| Domain    | Chunking needs                          | Answer style                                  | Risk profile                          |
|-----------|------------------------------------------|------------------------------------------------|----------------------------------------|
| Legal     | Preserve clause/section boundaries       | Precise, cites section/clause numbers          | Must never paraphrase obligations away |
| Medical   | Preserve full sentences around dosages/units | Cautious, flags missing info, no inferred dosages | Must never hallucinate a dosage or interaction |
| Academic  | Preserve paragraph/figure/table context  | Explanatory, can compare across papers          | Must attribute claims to correct paper |

Each domain gets its own **chunking heuristic** and **generation prompt template** (see `ml-service/app/domains.py`), which is also your paper's novel contribution angle.

## Architecture

```
React (Vite) frontend  →  Node/Express API  →  Python FastAPI (RAG service)
                                                        ↓
                                          ChromaDB (vectors)  +  Gemini API (generation, free tier)
                                                        ↓
                                             MongoDB (metadata, chat history)
```

## Repo layout

```
docmind/
├── frontend/       React + Vite chat UI, domain selector, source-highlight viewer
├── backend/        Node/Express — auth, document metadata, chat sessions, proxies to ml-service
└── ml-service/     Python FastAPI — parsing, chunking, embeddings, retrieval, generation
```

## Getting started

### 1. ml-service (Python)
```bash
cd ml-service
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add GEMINI_API_KEY (free — see below)
uvicorn main:app --reload --port 8000
```

**Getting a free Gemini API key (no card needed):**
1. Go to https://aistudio.google.com/apikey
2. Sign in with a Google account and click "Create API key"
3. Paste it into `ml-service/.env` as `GEMINI_API_KEY`

Free tier gives you `gemini-2.5-flash` at generous daily limits — plenty for development and your demo. No billing setup required.

### 2. backend (Node)
```bash
cd backend
npm install
cp .env.example .env   # set MONGO_URI, ML_SERVICE_URL
npm run dev
```

### 3. frontend (React)
```bash
cd frontend
npm install
npm run dev
```

## Status
Scaffold stage — see each service's TODOs. Next milestones: document upload/parsing pipeline, then embedding + retrieval wiring, then the custom re-ranking algorithm (the research contribution).
