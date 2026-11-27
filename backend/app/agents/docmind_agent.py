import logging
import time

from app.services.query_orchestrator import run_query_pipeline
from app.services.response_generator import generate_grounded_response
from app.research_modules.conversational_memory import update_memory
from app.services.conversation_store import reset_query_progress, update_query_progress

logger = logging.getLogger(__name__)


def run_docmind_agent(
    query: str,
    conversation_id: str,
    document_id: str | None = None,
    document_ids: list[str] | None = None,
    token_budget: int = 1500,
    candidate_count: int = 20,
    mode: str = "General",
) -> dict:
    if not query or not query.strip():
        raise ValueError("Query cannot be empty.")

    if not conversation_id or not conversation_id.strip():
        raise ValueError("Conversation ID cannot be empty.")

    def progress(stage, status, duration=None, error=None):
        update_query_progress(conversation_id, stage, status, duration, error)

    reset_query_progress(conversation_id)
    progress("CSM", "pending")
    progress("Hybrid Retrieval", "pending")
    progress("EACG", "pending")
    progress("CBA", "pending")
    progress("CDCR", "pending")
    progress("Agno", "pending")
    pipeline_result = run_query_pipeline(
        conversation_id=conversation_id,
        query=query,
        document_id=document_id,
        document_ids=document_ids,
        token_budget=token_budget,
        candidate_count=candidate_count,
        progress_callback=progress,
    )

    progress("Agno", "running")
    llm_started = time.perf_counter()
    try:
        response_result = generate_grounded_response(
            query=query,
            pipeline_result=pipeline_result,
            mode=mode,
        )
    except Exception as error:
        progress("Agno", "failed", time.perf_counter() - llm_started, str(error))
        raise
    progress("Agno", "completed", time.perf_counter() - llm_started)

    update_memory(
        conversation_id=conversation_id,
        user_message=query,
        assistant_response=response_result["answer"],
    )

    return {
        "conversation_id": conversation_id,
        "query": query,
        "answer": response_result["answer"],
        "model": response_result["model"],
        "agent": "DocMind Intelligence Agent",
        "sources": response_result["sources"],
        "evidence_count": response_result["evidence_count"],
        "conflict_count": response_result["conflict_count"],
        "followup_detected": pipeline_result.get("followup_detected"),
        "retrieval_query": pipeline_result.get("retrieval_query"),
        "pipeline": pipeline_result.get("pipeline", []),
        "diagnostics": {
            "timings_seconds": {
                **pipeline_result.get("diagnostics", {}).get("timings_seconds", {}),
                **response_result.get("diagnostics", {}).get("timings_seconds", {}),
            }
        },
        "mode": mode,
    }


def create_docmind_agent():
    """Compatibility helper for existing imports."""
    from agno.agent import Agent
    from app.services.llm_service import get_local_llm

    return Agent(
        name="DocMind Intelligence Agent",
        model=get_local_llm(),
        markdown=True,
    )
