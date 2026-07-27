from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional

from app.domains import Domain
from app.retrieval import retrieve
from app.generation import generate_answer
from app.modules.pipeline import run_pipeline

router = APIRouter(prefix="/query", tags=["query"])


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class QueryRequest(BaseModel):
    collection_id: str
    domain: Domain
    question: str
    top_k: int = 8
    chat_history: Optional[List[ChatMessage]] = None


@router.post("/ask")
async def ask(req: QueryRequest):
    """The original, simple RAG path — unchanged, still what the frontend calls."""
    chunks = retrieve(req.collection_id, req.question, k=req.top_k)

    history = (
        [m.model_dump() for m in req.chat_history] if req.chat_history else None
    )

    result = generate_answer(
        query=req.question,
        chunks=chunks,
        domain=req.domain,
        chat_history=history,
    )
    return result


@router.post("/ask_advanced")
async def ask_advanced(req: QueryRequest):
    """
    Runs the full CSM -> retrieval -> EACG -> CBA -> CDCR -> generation
    pipeline. Right now EACG/CBA/CDCR are naive baselines (see each
    module's docstring), so answers should come out equivalent to /ask —
    this endpoint exists to prove the wiring works before we swap in real
    algorithms one module at a time. Not called by the frontend yet.
    """
    history = (
        [m.model_dump() for m in req.chat_history] if req.chat_history else None
    )
    result = run_pipeline(
        collection_id=req.collection_id,
        domain=req.domain,
        question=req.question,
        top_k=req.top_k,
        chat_history=history,
    )
    return {
        "answer": result.answer,
        "sources": result.sources,
        "reformulated_query": result.reformulated_query,
        "conflicts_detected": result.conflicts_detected,
    }
