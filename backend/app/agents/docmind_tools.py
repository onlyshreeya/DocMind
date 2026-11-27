import json

from app.services.query_orchestrator import run_query_pipeline


def retrieve_docmind_context(
    query: str,
    conversation_id: str,
    document_id: str = "",
    token_budget: int = 1500,
    candidate_count: int = 20,
) -> str:
    """
    Retrieve grounded evidence from DocMind's existing intelligence pipeline.

    Uses conversational memory, hybrid retrieval, EACG, CBA and CDCR.
    Returns document evidence and source metadata for answer generation.

    Args:
        query: The user's current question.
        conversation_id: Unique conversation identifier.
        document_id: Optional document ID to restrict retrieval.
        token_budget: Maximum context allocation budget.
        candidate_count: Number of retrieval candidates.
    """

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    if not conversation_id.strip():
        raise ValueError("Conversation ID cannot be empty.")

    result = run_query_pipeline(
        conversation_id=conversation_id,
        query=query,
        document_id=document_id.strip() or None,
        token_budget=token_budget,
        candidate_count=candidate_count,
    )

    # Send the selected context and supporting metadata to the LLM.
    payload = {
        "retrieval_query": result.get("retrieval_query"),
        "followup_detected": result.get("followup_detected"),
        "context_entities": result.get("context_entities"),
        "context_allocation": result.get("context_allocation"),
        "graph_expansion": result.get("graph_expansion"),
        "conflict_detection": result.get("conflict_detection"),
        "retrieval": result.get("retrieval"),
    }

    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        default=str,
    )

    # Keep tool output bounded for the local model.
    if len(serialized) > 24000:
        serialized = serialized[:24000] + (
            "\n[Evidence output truncated due to context limits.]"
        )

    return serialized