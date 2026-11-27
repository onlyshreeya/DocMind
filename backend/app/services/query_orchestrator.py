import json
import time
from pathlib import Path

from app.research_modules.conversational_memory import (
    rewrite_followup_query,
)
from app.research_modules.context_allocator import allocate_context
from app.research_modules.conflict_detector import detect_conflicts
from app.services.vector_store import hybrid_search
from app.services.graph_store import (
    load_graph,
    expand_entity,
)


def find_query_entities(query: str, entities: list[dict] | None = None) -> list[dict]:
    """Find graph entities whose names or aliases appear in the query."""

    entities = entities if entities is not None else list(load_graph().get("entities", {}).values())
    query_lower = query.casefold()

    matched = []

    for entity in entities:
        canonical_name = entity.get("canonical_name", "")
        aliases = entity.get("aliases", [])

        names = [canonical_name] + aliases

        if any(
            name and name.casefold() in query_lower
            for name in names
        ):
            matched.append(entity)

    return matched


def expand_query_graph(query: str, document_ids: list[str] | None = None) -> list[dict]:
    """Expand matched entities into their connected document evidence."""

    graph = load_graph()
    matched_entities = find_query_entities(
        query, list(graph.get("entities", {}).values())
    )
    if document_ids is not None:
        allowed = set(document_ids)
        matched_entities = [entity for entity in matched_entities
                            if allowed.intersection(entity.get("document_ids", []))]
    expansions = []

    for entity in matched_entities:
        entity_id = entity.get("entity_id") or entity.get("id")

        if not entity_id:
            continue

        expansion = expand_entity(entity_id, graph=graph, document_ids=document_ids)

        expansions.append({
            "entity": entity,
            "expansion": expansion,
        })

    return expansions


def _document_ids_named_in_query(query: str) -> list[str]:
    """Resolve explicit library filenames in a question to document IDs."""
    registry = Path(__file__).resolve().parents[3] / "storage" / "documents.json"
    try:
        documents = json.loads(registry.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    normalized_query = query.casefold()
    return [
        str(item["id"]) for item in documents
        if item.get("id") and item.get("filename")
        and str(item["filename"]).casefold() in normalized_query
    ]


def run_query_pipeline(
    conversation_id: str,
    query: str,
    document_id: str | None = None,
    document_ids: list[str] | None = None,
    token_budget: int = 1500,
    candidate_count: int = 20,
    progress_callback=None,
) -> dict:
    """
    Run the first five DocMind intelligence stages.

    CSM -> Hybrid Retrieval -> EACG -> CBA -> CDCR
    """

    if not conversation_id.strip():
        raise ValueError("conversation_id cannot be empty.")

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    def report(stage, status, duration=None, error=None):
        if progress_callback:
            progress_callback(stage, status, duration, error)

    report("CSM", "running")
    # Stage 1: Conversational State Memory
    stage_started = time.perf_counter()
    try:
        memory_result = rewrite_followup_query(
            conversation_id=conversation_id,
            current_query=query,
        )
    except Exception as error:
        report("CSM", "failed", time.perf_counter() - stage_started, str(error))
        raise

    retrieval_query = memory_result["rewritten_query"]
    csm_seconds = time.perf_counter() - stage_started
    report("CSM", "completed", csm_seconds)

    # Stage 2: Hybrid Retrieval
    named_document_ids = _document_ids_named_in_query(retrieval_query)
    report("Hybrid Retrieval", "running")
    retrieval_started = time.perf_counter()
    try:
        retrieval_result = hybrid_search(
            query=retrieval_query,
            document_id=(document_id if document_ids is None else None),
            document_ids=(document_ids if document_ids is not None else (named_document_ids or None)),
            top_k=candidate_count,
        )
    except Exception as error:
        report("Hybrid Retrieval", "failed", time.perf_counter() - retrieval_started, str(error))
        raise

    if isinstance(retrieval_result, dict):
        retrieved_chunks = retrieval_result.get("results", [])
    else:
        retrieved_chunks = retrieval_result
    retrieval_diagnostics = (
        retrieval_result.get("diagnostics", {})
        if isinstance(retrieval_result, dict) else {}
    )
    report("Hybrid Retrieval", "completed", time.perf_counter() - retrieval_started)

    # Stage 3: Entity-Anchored Cross-Document Graph
    stage_started = time.perf_counter()
    report("EACG", "running")
    try:
        graph_expansions = expand_query_graph(retrieval_query, document_ids=document_ids)
    except Exception as error:
        report("EACG", "failed", time.perf_counter() - stage_started, str(error))
        raise
    eacg_seconds = time.perf_counter() - stage_started
    report("EACG", "completed", eacg_seconds)

    # Stage 4: Context-Budget Allocator
    stage_started = time.perf_counter()
    report("CBA", "running")
    try:
        allocation_result = allocate_context(
            query=retrieval_query,
            document_id=document_id,
            token_budget=token_budget,
            candidate_count=candidate_count,
            retrieved_candidates=retrieved_chunks,
        )
    except Exception as error:
        report("CBA", "failed", time.perf_counter() - stage_started, str(error))
        raise
    cba_seconds = time.perf_counter() - stage_started
    report("CBA", "completed", cba_seconds)

    # Stage 5: Cross-Document Conflict Resolution
    stage_started = time.perf_counter()
    report("CDCR", "running")
    try:
        conflict_result = detect_conflicts(
            min_documents=2,
            evidence=allocation_result.get("chunks", []),
        )
    except Exception as error:
        report("CDCR", "failed", time.perf_counter() - stage_started, str(error))
        raise
    cdcr_seconds = time.perf_counter() - stage_started
    report("CDCR", "completed", cdcr_seconds)

    matched_entity_ids = {
        item["entity"].get("entity_id")
        or item["entity"].get("id")
        for item in graph_expansions
    }

    relevant_conflicts = [
        conflict
        for conflict in conflict_result.get("conflicts", [])
        if not conflict.get("entity_id") or conflict.get("entity_id") in matched_entity_ids
    ]

    return {
        "conversation_id": conversation_id,
        "original_query": query,
        "retrieval_query": retrieval_query,
        "followup_detected": memory_result["is_followup"],
        "context_entities": memory_result["context_used"],
        "pipeline": [
            "CSM",
            "HYBRID_RETRIEVAL",
            "EACG",
            "CBA",
            "CDCR",
        ],
        "retrieval": {
            "candidate_count": len(retrieved_chunks),
            "results": retrieved_chunks,
        },
        "graph_expansion": {
            "matched_entity_count": len(graph_expansions),
            "entities": graph_expansions,
        },
        "context_allocation": allocation_result,
        "conflict_detection": {
            "conflict_count": len(relevant_conflicts),
            "conflicts": relevant_conflicts,
        },
        "diagnostics": {
            "timings_seconds": {
                "query_embedding_generation": retrieval_diagnostics.get("query_embedding_generation_seconds", 0.0),
                "chromadb_dense_retrieval": retrieval_diagnostics.get("chromadb_dense_retrieval_seconds", 0.0),
                "bm25_lexical_retrieval": retrieval_diagnostics.get("bm25_lexical_retrieval_seconds", 0.0),
                "hybrid_result_fusion": retrieval_diagnostics.get("hybrid_result_fusion_seconds", 0.0),
                "csm_query_rewriting": csm_seconds,
                "eacg_graph_expansion": eacg_seconds,
                "cba_context_allocation": cba_seconds,
                "cdcr_conflict_detection": cdcr_seconds,
            },
        },
}

