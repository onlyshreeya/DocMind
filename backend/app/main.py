from fastapi import Body
from app.services.vector_store import index_chunks, hybrid_search
from app.services.query_orchestrator import run_query_pipeline
import json
import uuid
from app.services.evidence_service import resolve_chunk_evidence
from datetime import datetime, timezone
from pathlib import Path
from app.ingestion.chunker import chunk_document
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.services.processing_coordinator import process_document_pipeline
from app.services.conversation_store import get_conversation, save_conversation, remove_document_from_conversations
from starlette.concurrency import run_in_threadpool
from app.ingestion.parser import parse_document
import logging
import time
from app.research_modules.eacg import (
    process_document_graph,
    list_graph_entities,
    get_entity_evidence,
    find_cross_document_connections,
)
from app.research_modules.conversational_memory import (
    update_memory,
    rewrite_followup_query,
    get_conversation_memory,
)
from app.research_modules.context_allocator import allocate_context
from app.research_modules.conflict_detector import detect_conflicts
logger = logging.getLogger(__name__)

# --------------------------------------------------
# PROJECT PATHS
# --------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[2]

STORAGE_DIR = PROJECT_DIR / "storage"
UPLOAD_DIR = STORAGE_DIR / "uploads"
PROCESSED_DIR = STORAGE_DIR / "processed"

METADATA_FILE = STORAGE_DIR / "documents.json"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_FILE_SIZE = 25 * 1024 * 1024


# --------------------------------------------------
# JSON STORAGE
# Temporary metadata persistence until MongoDB.
# --------------------------------------------------

def load_documents():
    if not METADATA_FILE.exists():
        return []

    try:
        return json.loads(
            METADATA_FILE.read_text(encoding="utf-8")
        )
    except (json.JSONDecodeError, OSError):
        return []


def save_documents(documents):
    temporary_file = METADATA_FILE.with_suffix(".tmp")

    temporary_file.write_text(
        json.dumps(documents, indent=4),
        encoding="utf-8"
    )

    temporary_file.replace(METADATA_FILE)


def update_document(document_id, updates):
    documents = load_documents()

    for document in documents:
        if document["id"] == document_id:
            document.update(updates)
            save_documents(documents)
            return document

    return None


# --------------------------------------------------
# APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="DocMind API",
    description="Context-Aware Multi-Document Intelligence",
    version="1.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# --------------------------------------------------
# HEALTH
# --------------------------------------------------

@app.get("/")
async def root():
    return {
        "application": "DocMind",
        "message": "Document Intelligence API is running",
        "version": "1.1.0"
    }


@app.get("/api/health")
async def health():
    return {
        "status": "healthy",
        "service": "DocMind Backend",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


# --------------------------------------------------
# UPLOAD DOCUMENT
# --------------------------------------------------

@app.post("/api/documents/upload")
async def upload_document(file: UploadFile = File(...)):

    original_name = Path(file.filename or "").name
    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and TXT files are supported."
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Maximum file size is 25 MB."
        )

    document_id = str(uuid.uuid4())
    stored_name = f"{document_id}{extension}"

    destination = UPLOAD_DIR / stored_name
    destination.write_bytes(content)

    document = {
        "id": document_id,
        "filename": original_name,
        "stored_filename": stored_name,
        "file_type": extension.lstrip("."),
        "file_size": len(content),
        "domain": "general",
        "status": "uploaded",
        "element_count": 0,
        "uploaded_at": datetime.now(timezone.utc).isoformat()
    }

    documents = load_documents()
    documents.append(document)
    save_documents(documents)

    return {
        "message": "Document uploaded successfully",
        "document": document
    }


# --------------------------------------------------
# PROCESS DOCUMENT
# --------------------------------------------------

@app.post("/api/documents/{document_id}/process")
async def process_document(document_id: str):

    documents = load_documents()

    document = next(
        (item for item in documents if item["id"] == document_id),
        None
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    file_path = UPLOAD_DIR / document["stored_filename"]

    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Original document file is missing."
        )

    update_document(document_id, {
        "status": "processing",
        "processing_error": None
    })

    try:
        elements = parse_document(file_path)

        if not elements:
            raise ValueError(
                "No readable document elements were extracted."
            )

        result = {
            "document_id": document_id,
            "filename": document["filename"],
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "element_count": len(elements),
            "elements": elements
        }

        output_file = PROCESSED_DIR / f"{document_id}.json"

        output_file.write_text(
            json.dumps(result, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

        update_document(document_id, {
            "status": "processed",
            "element_count": len(elements),
            "processed_at": result["processed_at"],
            "processing_error": None
        })

        return {
            "message": "Document processed successfully",
            "document_id": document_id,
            "element_count": len(elements),
            "elements": elements
        }

    except Exception as error:
        update_document(document_id, {
            "status": "failed",
            "processing_error": str(error)
        })

        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {error}"
        )


# --------------------------------------------------
# DOCUMENT LIBRARY
# --------------------------------------------------

@app.get("/api/documents")
async def get_documents():

    documents = load_documents()

    return {
        "total": len(documents),
        "documents": documents
    }


# --------------------------------------------------
# GET EXTRACTED ELEMENTS
# --------------------------------------------------

@app.get("/api/documents/{document_id}/elements")
async def get_document_elements(document_id: str):

    documents = load_documents()

    document = next(
        (item for item in documents if item["id"] == document_id),
        None
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    output_file = PROCESSED_DIR / f"{document_id}.json"
    unified_file = PROCESSED_DIR / f"{document_id}_unified.json"

    if unified_file.exists():
        output_file = unified_file

    if not output_file.exists():
        raise HTTPException(
            status_code=409,
            detail="Document has not been processed yet."
        )

    result = json.loads(output_file.read_text(encoding="utf-8"))
    return result


# --------------------------------------------------
# DELETE DOCUMENT
# --------------------------------------------------



@app.post("/api/documents/{document_id}/chunk")
async def chunk_processed_document(document_id: str):
    documents = load_documents()

    document = next(
        (item for item in documents if item["id"] == document_id),
        None,
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    processed_file = PROCESSED_DIR / f"{document_id}.json"
    unified_file = PROCESSED_DIR / f"{document_id}_unified.json"

    if unified_file.exists():
        processed_file = unified_file

    if not processed_file.exists():
        raise HTTPException(
            status_code=409,
            detail="Document must be processed before chunking",
        )

    try:
        result = json.loads(
            processed_file.read_text(encoding="utf-8")
        )

        elements = result.get("elements", [])

        chunk_result = chunk_document(
            elements=elements,
            document_id=document_id,
            parent_size=3000,
            child_size=1000,
        )

        chunk_file = PROCESSED_DIR / f"{document_id}_chunks.json"

        chunk_file.write_text(
            json.dumps(chunk_result, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        update_document(document_id, {
            "status": "chunked",
            "parent_count": chunk_result["parent_count"],
            "chunk_count": chunk_result["chunk_count"],
        })

        return chunk_result

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Chunking failed: {error}",
        )


@app.delete("/api/documents/{document_id}")
async def delete_document(document_id: str):

    documents = load_documents()

    document = next(
        (item for item in documents if item["id"] == document_id),
        None
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    original_file = UPLOAD_DIR / document["stored_filename"]
    processed_files = [
        PROCESSED_DIR / f"{document_id}.json",
        PROCESSED_DIR / f"{document_id}_unified.json",
        PROCESSED_DIR / f"{document_id}_chunks.json",
    ]

    if original_file.exists():
        original_file.unlink()

    for processed_file in processed_files:
        if processed_file.exists():
            processed_file.unlink()

    documents = [
        item for item in documents
        if item["id"] != document_id
    ]

    save_documents(documents)
    remove_document_from_conversations(document_id)

    return {
        "message": "Document and processed data deleted successfully"
    }


@app.post("/api/documents/{document_id}/index")
async def index_processed_chunks(document_id: str):
    chunk_file = PROCESSED_DIR / f"{document_id}_chunks.json"

    if not chunk_file.exists():
        raise HTTPException(
            status_code=409,
            detail="Chunk the document before indexing it",
        )

    try:
        data = json.loads(
            chunk_file.read_text(encoding="utf-8")
        )

        chunks = data.get("chunks", [])

        result = index_chunks(chunks)

        update_document(document_id, {
            "status": "indexed",
            "indexed_chunk_count": result["indexed_count"],
        })

        return {
            "document_id": document_id,
            **result,
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Indexing failed: {error}",
        )



@app.post("/api/search")
async def semantic_search(payload: dict = Body(...)):
    query = str(payload.get("query", "")).strip()
    document_id = payload.get("document_id")
    document_ids = payload.get("document_ids")
    top_k = int(payload.get("top_k", 5))

    if not query:
        raise HTTPException(
            status_code=400,
            detail="Search query is required",
        )

    if not 1 <= top_k <= 20:
        raise HTTPException(
            status_code=400,
            detail="top_k must be between 1 and 20",
        )

    try:
        return hybrid_search(
            query=query,
            document_id=document_id,
            document_ids=document_ids,
            top_k=top_k,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Hybrid search failed: {error}",
        )


@app.post("/api/documents/{document_id}/pipeline")
async def run_document_pipeline(document_id: str):
    """
    Run the OCR-aware unified ingestion pipeline
    for one uploaded document.
    """

    try:
        stage_names = ["inspection", "extraction", "normalization", "chunking", "embedding", "vector_indexing", "eacg_indexing"]
        update_document(document_id, {
            "status": "processing",
            "processing_stages": [{"stage": name, "status": "pending"} for name in stage_names],
            "processing_error": None,
        })

        def on_progress(event):
            documents = load_documents()
            record = next((item for item in documents if item.get("id") == document_id), None)
            if not record:
                return
            stages = record.get("processing_stages", [])
            for stage in stages:
                if stage.get("stage") == event["stage"]:
                    stage.update(event)
            record["processing_stage"] = event["stage"]
            record["processing_stages"] = stages
            save_documents(documents)

        result = await run_in_threadpool(
            process_document_pipeline,
            document_id,
            progress_callback=on_progress,
        )
        final_status = result.get("status", "processed")
        update_document(document_id, {
            "status": final_status,
            "processing_error": result.get("indexing_error"),
            "pipeline_result": {
                "native_element_count": result.get("native_element_count"),
                "ocr_element_count": result.get("ocr_element_count"),
                "chunk_count": result.get("chunk_count"),
                "indexed_chunk_count": result.get("indexed_chunk_count"),
                "graph_indexing": result.get("graph_indexing"),
            },
        })

        return {
            "message": "Document pipeline execution completed.",
            "result": result,
        }

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        logger.exception(
            "Document pipeline failed: %s",
            document_id,
        )

        current_documents = load_documents()
        current = next((item for item in current_documents if item.get("id") == document_id), None)
        if current is not None:
            stages = current.get("processing_stages", [])
            running = next((stage for stage in stages if stage.get("status") == "running"), None)
            if running:
                running.update({"status": "failed", "error": str(error)})
            current.update({"status": "failed", "processing_error": str(error), "processing_stages": stages})
            save_documents(current_documents)

        raise HTTPException(
            status_code=500,
            detail=str(error),
        )


@app.post("/api/documents/{document_id}/graph")
async def build_document_graph(document_id: str):
    try:
        result = process_document_graph(document_id)
        return {
            "message": "EACG graph construction completed.",
            "result": result,
        }
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        logger.exception("EACG graph construction failed")
        raise HTTPException(status_code=500, detail=str(error))


@app.get("/api/graph/entities")
async def get_graph_entities(entity_type: str | None = None):
    try:
        entities = list_graph_entities(entity_type)
        return {
            "entity_count": len(entities),
            "entities": entities,
        }
    except Exception as error:
        logger.exception("Could not retrieve graph entities")
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/api/graph/expand")
async def expand_graph_entity(entity_id: str):
    try:
        result = get_entity_evidence(entity_id)

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Entity not found in the graph.",
            )

        return result

    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not expand graph entity")
        raise HTTPException(status_code=500, detail=str(error))

@app.get("/api/graph/cross-document")
async def get_cross_document_connections(min_documents: int = 2):
    if min_documents < 2:
        raise HTTPException(
            status_code=400,
            detail="min_documents must be at least 2.",
        )

    try:
        connections = find_cross_document_connections(min_documents)

        return {
            "connection_count": len(connections),
            "connections": connections,
        }

    except Exception as error:
        logger.exception("Cross-document graph retrieval failed")
        raise HTTPException(status_code=500, detail=str(error))
    

@app.post("/api/context/allocate")
async def run_context_allocation(payload: dict):
    try:
        query = payload.get("query", "")
        document_id = payload.get("document_id")
        token_budget = int(payload.get("token_budget", 1500))
        candidate_count = int(payload.get("candidate_count", 20))
        relevance_weight = float(
            payload.get("relevance_weight", 0.7)
        )

        result = allocate_context(
            query=query,
            document_id=document_id,
            token_budget=token_budget,
            candidate_count=candidate_count,
            relevance_weight=relevance_weight,
        )

        return {
            "message": "CBA context allocation completed.",
            "result": result,
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        logger.exception("CBA context allocation failed")
        raise HTTPException(status_code=500, detail=str(error))

@app.get("/api/conflicts")
async def get_document_conflicts(min_documents: int = 2):
    try:
        if min_documents < 2:
            raise ValueError("min_documents must be at least 2.")

        result = detect_conflicts(min_documents=min_documents)

        return {
            "message": "CDCR conflict detection completed.",
            "result": result,
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        logger.exception("CDCR conflict detection failed")
        raise HTTPException(status_code=500, detail=str(error))
    

@app.post("/api/conversation/memory/update")
async def update_conversation_memory(payload: dict):
    try:
        conversation_id = payload.get("conversation_id", "")
        user_message = payload.get("user_message", "")
        assistant_response = payload.get("assistant_response", "")

        if not conversation_id:
            raise ValueError("conversation_id is required.")

        memory = update_memory(
            conversation_id=conversation_id,
            user_message=user_message,
            assistant_response=assistant_response,
        )

        return {
            "message": "Conversation memory updated.",
            "turn_count": len(memory["turns"]),
            "entities": memory["entities"],
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        logger.exception("Memory update failed")
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/api/conversation/rewrite")
async def rewrite_conversation_query(payload: dict):
    try:
        conversation_id = payload.get("conversation_id", "")
        query = payload.get("query", "")

        if not conversation_id:
            raise ValueError("conversation_id is required.")

        result = rewrite_followup_query(
            conversation_id=conversation_id,
            current_query=query,
        )

        return result

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        logger.exception("Follow-up query rewriting failed")
        raise HTTPException(status_code=500, detail=str(error))


@app.get("/api/conversation/{conversation_id}/memory")
async def read_conversation_memory(conversation_id: str):
    try:
        return get_conversation_memory(conversation_id)

    except Exception as error:
        logger.exception("Reading conversation memory failed")
        raise HTTPException(status_code=500, detail=str(error))
    
    
@app.post("/api/query/pipeline")
async def execute_query_pipeline(payload: dict):
    try:
        conversation_id = payload.get("conversation_id", "")
        query = payload.get("query", "")
        document_id = payload.get("document_id")
        requested_ids = payload.get("document_ids")

        if requested_ids is not None and not isinstance(requested_ids, list):
            raise HTTPException(status_code=400, detail="document_ids must be a list.")
        if requested_ids is not None:
            document_ids = [str(item) for item in requested_ids if item]
        elif document_id:
            document_ids = [str(document_id)]
        else:
            saved = get_conversation(str(conversation_id)) if conversation_id else None
            document_ids = (saved or {}).get("document_ids", [])

        allowed_ids = {
            str(item.get("id")) for item in load_documents()
            if item.get("id") and item.get("status") not in {
                "deleted", "failed", "uploaded", "processing", "index_failed"
            }
        }
        if set(document_ids) - allowed_ids:
            raise HTTPException(status_code=404, detail="One or more conversation documents are unavailable.")

        token_budget = int(payload.get("token_budget", 1500))
        candidate_count = int(payload.get("candidate_count", 20))

        result = run_query_pipeline(
            conversation_id=conversation_id,
            query=query,
            document_id=document_id,
            document_ids=document_ids,
            token_budget=token_budget,
            candidate_count=candidate_count,
            
        )

        return {
            "message": "DocMind intelligence pipeline executed.",
            "result": result,
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        logger.exception("DocMind query pipeline failed")
        raise HTTPException(status_code=500, detail=str(error))
    
# --------------------------------------------------
# SOURCE EVIDENCE RETRIEVAL
# --------------------------------------------------

@app.post("/api/evidence/resolve")
async def resolve_source_evidence(payload: dict):
    try:
        chunk = payload.get("chunk")

        if not isinstance(chunk, dict):
            raise ValueError("A valid retrieved chunk is required.")

        result = resolve_chunk_evidence(chunk)

        return {
            "message": "Source evidence resolution completed.",
            "result": result,
        }

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        logger.exception("Source evidence resolution failed")
        raise HTTPException(status_code=500, detail=str(error))

# --------------------------------------------------
# DOCMIND LLM CHAT
# --------------------------------------------------

from app.agents.docmind_agent import run_docmind_agent


@app.post("/api/chat")
def chat_with_docmind(payload: dict = Body(...)):
    request_started = time.perf_counter()
    try:
        query = str(payload.get("query", "")).strip()
        conversation_id = str(
            payload.get("conversation_id", "")
        ).strip()
        document_id = payload.get("document_id")
        requested_ids = payload.get("document_ids")
        saved_conversation = get_conversation(conversation_id) if conversation_id else None
        mode = str(payload.get("mode", (saved_conversation or {}).get("mode", "General"))).strip().title()

        token_budget = int(payload.get("token_budget", 1500))
        candidate_count = int(payload.get("candidate_count", 20))

        if not query:
            raise HTTPException(
                status_code=400,
                detail="Query is required."
            )

        if mode not in {"Legal", "Academic", "General"}:
            raise HTTPException(
                status_code=400,
                detail="Mode must be Legal, Academic, or General."
            )

        if not conversation_id:
            raise HTTPException(
                status_code=400,
                detail="Conversation ID is required."
            )

        if not 100 <= token_budget <= 6000:
            raise HTTPException(
                status_code=400,
                detail="Token budget must be between 100 and 6000."
            )

        if not 1 <= candidate_count <= 50:
            raise HTTPException(
                status_code=400,
                detail="Candidate count must be between 1 and 50."
            )

        if requested_ids is not None:
            if not isinstance(requested_ids, list):
                raise HTTPException(status_code=400, detail="document_ids must be a list.")
            scope_ids = [str(item) for item in requested_ids if item]
        elif document_id:
            scope_ids = [str(document_id)]
        else:
            scope_ids = (saved_conversation or {}).get("document_ids", [])

        allowed_ids = {
            str(item.get("id")) for item in load_documents()
            if item.get("id") and item.get("status") not in {
                "deleted", "failed", "uploaded", "processing", "index_failed"
            }
        }
        unknown_ids = set(scope_ids) - allowed_ids
        if unknown_ids:
            raise HTTPException(status_code=404, detail="One or more conversation documents are unavailable.")
        conversation_record = save_conversation(conversation_id, mode, scope_ids)

        result = run_docmind_agent(
            query=query,
            conversation_id=conversation_id,
            document_id=document_id,
            document_ids=conversation_record["document_ids"],
            token_budget=token_budget,
            candidate_count=candidate_count,
            mode=mode,
        )
        result.setdefault("diagnostics", {}).setdefault("timings_seconds", {})[
            "total_api_response"
        ] = time.perf_counter() - request_started

        return {
            "message": "DocMind generated an answer.",
            "result": result,
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        logger.exception("DocMind chat generation failed")
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


@app.get("/api/conversations/{conversation_id}")
def read_conversation(conversation_id: str):
    conversation = get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": conversation}


@app.put("/api/conversations/{conversation_id}")
def write_conversation(conversation_id: str, payload: dict = Body(...)):
    mode = str(payload.get("mode", "General")).strip().title()
    document_ids = payload.get("document_ids", [])
    if not isinstance(document_ids, list):
        raise HTTPException(status_code=400, detail="document_ids must be a list.")
    allowed_ids = {
        str(item.get("id")) for item in load_documents()
        if item.get("id") and item.get("status") not in {
            "deleted", "failed", "uploaded", "processing", "index_failed"
        }
    }
    if set(map(str, document_ids)) - allowed_ids:
        raise HTTPException(status_code=404, detail="One or more conversation documents are unavailable.")
    try:
        conversation = save_conversation(conversation_id, mode, list(map(str, document_ids)))
        return {"conversation": conversation}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
