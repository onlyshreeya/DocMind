import re

from app.services.vector_store import hybrid_search
from app.research_modules.entity_extractor import extract_entities
from app.retrieval.hybrid_retriever import STOPWORDS


def estimate_tokens(text: str) -> int:
    """Lightweight token estimate; not an exact model tokenizer."""
    return max(1, len(text) // 4) if text else 0


def tokenize(text: str) -> set[str]:
    return {
        token for token in re.findall(r"\b[a-zA-Z0-9]+\b", text.casefold())
        if token not in STOPWORDS
    }


def calculate_similarity(text_a: str, text_b: str) -> float:
    """Jaccard similarity between two chunks."""
    tokens_a = tokenize(text_a)
    tokens_b = tokenize(text_b)

    if not tokens_a or not tokens_b:
        return 0.0

    intersection = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)

    return intersection / union if union else 0.0


def normalize_relevance(candidates: list[dict]) -> list[dict]:
    """Convert retrieval scores into comparable 0-1 relevance values."""
    raw_scores = [
        float(item.get("hybrid_score", 0) or 0)
        for item in candidates
    ]

    minimum = min(raw_scores, default=0)
    maximum = max(raw_scores, default=0)

    for index, item in enumerate(candidates):
        if maximum > minimum:
            relevance = (
                (raw_scores[index] - minimum)
                / (maximum - minimum)
            )
        else:
            relevance = 1.0 / (index + 1)

        rank_relevance = 1.0 / (index + 1)

        item["_relevance"] = (
            0.8 * relevance + 0.2 * rank_relevance
        )

    return candidates


def allocate_context(
    query: str,
    document_id: str | None = None,
    token_budget: int = 1500,
    candidate_count: int = 20,
    relevance_weight: float = 0.7,
    retrieved_candidates: list[dict] | None = None,
):
    """
    Select diverse evidence within the token budget.

    If retrieved_candidates are supplied, reuse them instead of
    performing another vector-store retrieval.
    """

    if not query or not query.strip():
        raise ValueError("Query cannot be empty.")

    if token_budget < 1:
        raise ValueError("Token budget must be positive.")

    if candidate_count < 1:
        raise ValueError("Candidate count must be positive.")

    if not 0 <= relevance_weight <= 1:
        raise ValueError("relevance_weight must be between 0 and 1.")

    if retrieved_candidates is None:
        retrieval = hybrid_search(
            query=query,
            document_id=document_id,
            top_k=candidate_count,
        )

        if isinstance(retrieval, dict):
            candidates = retrieval.get("results", [])
        else:
            candidates = retrieval
    else:
        candidates = retrieved_candidates

    if not isinstance(candidates, list):
        raise ValueError("Hybrid retrieval returned an invalid result.")

    # Copy records so CBA does not mutate the original retrieval results.
    candidates = [
        dict(candidate)
        for candidate in candidates
        if isinstance(candidate, dict)
    ]

    multi_document_intent = bool(re.search(
        r"\b(compare|comparison|across|between|both|multiple|different documents|all documents|sources)\b",
        query,
        re.IGNORECASE,
    ))
    if candidates and not multi_document_intent:
        orgs_by_document = {}
        for candidate in candidates:
            metadata = candidate.get("metadata") or {}
            doc_id = metadata.get("document_id")
            text = candidate.get("text", "")
            orgs = {
                entity["canonical_name"] for entity in extract_entities(text)
                if entity.get("entity_type") == "ORG"
            }
            for match in re.finditer(r"(?im)^\s*(?:company|organisation|organization)\s*:\s*([^\r\n]+)", text):
                orgs.add(" ".join(match.group(1).casefold().split()))
            orgs_by_document.setdefault(doc_id, set()).update(orgs)
        primary_document = (candidates[0].get("metadata") or {}).get("document_id")
        primary_orgs = orgs_by_document.get(primary_document, set())
        if primary_orgs:
            ignored_suffixes = {"pvt", "private", "ltd", "limited", "inc", "llc", "llp", "ops"}
            primary_tokens = {
                token for name in primary_orgs for token in re.findall(r"[a-z0-9]+", name)
                if token not in ignored_suffixes
            }
            candidates = [candidate for candidate in candidates
                          if not orgs_by_document.get((candidate.get("metadata") or {}).get("document_id"))
                          or bool(primary_tokens & {
                              token for name in orgs_by_document[(candidate.get("metadata") or {}).get("document_id")]
                              for token in re.findall(r"[a-z0-9]+", name)
                              if token not in ignored_suffixes
                          })]

    unique_candidates = []
    seen_text = set()
    query_terms = tokenize(query)

    for candidate in candidates:
        text = candidate.get("text", "").strip()

        if not text:
            continue

        fingerprint = text.casefold()

        if fingerprint in seen_text:
            continue

        # Dense retrieval always returns a ranked list, even when every hit is
        # weak. Require at least one content-word match before spending context
        # on a chunk; this keeps unrelated generic validation material out.
        candidate_terms = tokenize(text)
        minimum_overlap = min(2, len(query_terms))
        if query_terms and len(query_terms & candidate_terms) < minimum_overlap:
            continue

        seen_text.add(fingerprint)

        metadata = candidate.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}

        candidate["_text"] = text
        candidate["_metadata"] = dict(metadata)

        token_count = (
            candidate.get("token_count_estimate")
            or metadata.get("token_count_estimate")
            or estimate_tokens(text)
        )

        candidate["_token_count"] = int(token_count)

        unique_candidates.append(candidate)

    candidates = normalize_relevance(unique_candidates)

    selected = []
    remaining = candidates.copy()
    used_tokens = 0

    while remaining:
        best_candidate = None
        best_score = -1.0

        for candidate in remaining:
            cost = candidate["_token_count"]

            if used_tokens + cost > token_budget:
                continue

            text = candidate["_text"]

            if selected:
                maximum_similarity = max(
                    calculate_similarity(text, chosen["_text"])
                    for chosen in selected
                )
                novelty = 1.0 - maximum_similarity
            else:
                novelty = 1.0

            relevance = candidate["_relevance"]

            objective_score = (
                relevance_weight * relevance
                + (1 - relevance_weight) * novelty
            )

            if objective_score > best_score:
                best_score = objective_score
                best_candidate = candidate

        if best_candidate is None:
            break

        best_candidate["allocation_score"] = round(best_score, 4)
        best_candidate["relevance_score"] = round(
            best_candidate["_relevance"], 4
        )

        selected.append(best_candidate)
        used_tokens += best_candidate["_token_count"]
        remaining.remove(best_candidate)

    output_chunks = []

    for candidate in selected:
        output_chunks.append({
            "chunk_id": (
                candidate.get("chunk_id")
                or candidate.get("id")
            ),
            "text": candidate["_text"],
            "metadata": candidate["_metadata"],
            "token_count_estimate": candidate["_token_count"],
            "hybrid_score": candidate.get("hybrid_score"),
            "relevance_score": candidate["relevance_score"],
            "allocation_score": candidate["allocation_score"],
            "retrieval_sources": candidate.get(
                "retrieval_sources", []
            ),
        })

    return {
        "query": query,
        "document_id": document_id,
        "token_budget": token_budget,
        "estimated_tokens_used": used_tokens,
        "remaining_tokens": token_budget - used_tokens,
        "candidate_count": len(candidates),
        "selected_count": len(output_chunks),
        "excluded_count": len(candidates) - len(output_chunks),
        "selection_method": "greedy_relevance_diversity",
        "chunks": output_chunks,
    }
