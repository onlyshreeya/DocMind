# DocMind research modules

The four research modules are stages in one shared query architecture. Legal, Academic, and General modes affect response framing; they do not swap retrieval or research systems.

```mermaid
flowchart LR
  Q[Question + conversation] --> CSM[CSM\nrewrite follow-up]
  CSM --> HR[Hybrid retrieval\nChroma dense + BM25]
  HR --> EACG[EACG\nscoped graph expansion]
  EACG --> CBA[CBA\nallocate evidence]
  CBA --> CDCR[CDCR\ncheck conflicts]
  CDCR --> AG[Agno\nframe grounded response]
```

## CSM — Conversational State Memory

CSM stores conversation turns and extracted context in JSON files under `storage/conversation_memory/`. On each query it checks whether the question is a follow-up, uses prior turns to resolve context, and returns a rewritten retrieval query plus context used. The query pipeline records its duration and exposes the stage state through `GET /api/conversations/{conversation_id}`.

The response generator receives the rewritten query and CSM context for resolving references. It does not receive the whole chat transcript as raw prompt history. The frontend transcript itself is kept in browser local storage.

## Hybrid retrieval

The retrieval service encodes the rewritten query with `sentence-transformers/all-MiniLM-L6-v2`, runs dense similarity search against ChromaDB, computes BM25 lexical scores for the query and candidate text, and fuses ranked lists with reciprocal rank fusion. Each candidate retains document identity and provenance metadata. Retrieval accepts one legacy document ID or an explicit list of conversation document IDs.

Hybrid retrieval is a shared pipeline stage, not a fifth research module. Its detailed timing breakdown is returned in the diagnostics object.

## EACG — Entity-Anchored Cross-Document Graph

EACG extracts entities and relationships from processed document evidence and stores graph data in `storage/knowledge_graph/graph.json`. At query time it looks for query-matched entities and expands their connected evidence. In chat, the matching entities and graph mentions are restricted to the conversation's document IDs. This supports cross-document connections within the documents deliberately attached to that conversation.

## CBA — Context-Budget Allocator

CBA receives hybrid retrieval candidates and selects a concise evidence set under a token budget. The response generator extracts factual context only from this allocation; it does not independently query ChromaDB or use the larger unallocated candidate list. The `/api/chat` default token budget is 1,500; the UI currently sends 1,200. The API accepts budgets from 100 to 6,000 tokens.

## CDCR — Cross-Document Conflict Resolution

CDCR checks the CBA-selected evidence for supported claim conflicts and associates them with source records. The conflict report is supplied to the response generator so it can describe conflicting values with their citations. CDCR reports conflicts; the system does not treat the module as an automatic source-of-truth adjudicator.

## Agno response generation

`backend/app/services/response_generator.py` reuses one Agno agent backed by the cached Ollama model wrapper. It receives the original question, CSM context, CBA-allocated evidence, CDCR report, and selected mode. It is instructed to use only supplied evidence, cite filenames/pages, and acknowledge insufficient evidence. If no evidence is allocated, the service returns an insufficient-evidence message without a model request.

Legal framing emphasizes supported clauses, obligations, risks, and wording. Academic framing distinguishes supported methods, findings, and limitations. General framing uses everyday language. These modes change interpretation and answer structure only.

## Citations and provenance

Unified elements retain document ID, source filename, page number, extraction method, element IDs, and coordinates where available. Chunk source spans preserve links to original elements. Sources in the API response are built from allocated evidence, not from all retrieved candidates. The frontend displays filename/page chips and opens extracted elements through `GET /api/documents/{document_id}/elements`.
