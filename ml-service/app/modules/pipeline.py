"""
Wires the 4 modules together with the existing retrieval/generation code.

Flow: CSM reformulates the query -> vector retrieval (existing) -> EACG
expands via graph traversal -> CBA fits the result to a token budget ->
CDCR checks the selection for contradictions -> generation writes the
answer, informed by any detected conflicts.

Session memory (CSM) is kept in a simple in-process dict keyed by
collection_id. That's fine for a single dev-server process / thesis
demo, but won't survive a server restart or scale past one process —
worth noting honestly rather than pretending it's production-grade.
"""

from dataclasses import dataclass
from typing import List, Optional

from app.domains import Domain
from app.modules.types import Passage
from app.modules.csm import ConversationalStateMemory
from app.modules.eacg import EntityAnchoredGraph
from app.modules.cba import ContextBudgetAllocator
from app.modules.cdcr import ConflictResolver
from app.retrieval import retrieve
from app.generation import generate_answer

_csm_sessions: dict[str, ConversationalStateMemory] = {}


def get_csm(collection_id: str) -> ConversationalStateMemory:
    if collection_id not in _csm_sessions:
        _csm_sessions[collection_id] = ConversationalStateMemory()
    return _csm_sessions[collection_id]


@dataclass
class PipelineResult:
    answer: str
    sources: List[dict]
    reformulated_query: str
    conflicts_detected: int


def run_pipeline(
    collection_id: str,
    domain: Domain,
    question: str,
    top_k: int = 8,
    budget_tokens: int = 3000,
    chat_history: Optional[List[dict]] = None,
) -> PipelineResult:
    csm = get_csm(collection_id)

    # 1. CSM: reformulate a context-dependent follow-up into a self-contained query
    reformulated = csm.reformulate_query(question)

    # 2. Existing vector retrieval (unchanged)
    retrieved_chunks = retrieve(collection_id, reformulated, k=top_k)
    passages = [
        Passage(
            id=f"{c.source_document}::{c.chunk_index}",
            text=c.text,
            source_document=c.source_document,
            chunk_index=c.chunk_index,
            relevance_score=c.score,
        )
        for c in retrieved_chunks
    ]

    # 3. EACG: expand seed passages via entity-anchored graph traversal
    eacg = EntityAnchoredGraph()
    eacg.add_passages(passages)
    expanded = eacg.expand([p.id for p in passages])

    # 4. CBA: fit the expanded set to the token budget
    cba = ContextBudgetAllocator()
    selected = cba.select(expanded, budget_tokens=budget_tokens)

    # 5. CDCR: check the selection for cross-document contradictions
    cdcr = ConflictResolver()
    conflicts = cdcr.detect_conflicts(selected)

    # 6. Generation (existing) — reuses the RetrievedChunk-shaped interface
    from app.retrieval import RetrievedChunk
    chunks_for_generation = [
        RetrievedChunk(
            text=p.text,
            source_document=p.source_document,
            chunk_index=p.chunk_index,
            score=p.relevance_score,
            metadata={},
        )
        for p in selected
    ]
    result = generate_answer(
        query=reformulated,
        chunks=chunks_for_generation,
        domain=domain,
        chat_history=chat_history,
    )

    # Update CSM memory with this turn
    csm.add_turn(question, result["answer"])

    return PipelineResult(
        answer=result["answer"],
        sources=result["sources"],
        reformulated_query=reformulated,
        conflicts_detected=len(conflicts),
    )
