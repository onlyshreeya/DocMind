"""
Module 4: Cross-Document Conflict Resolution (CDCR)

Intended algorithm (per the manuscript):
  - For every pair of selected passages (post-CBA), run an NLI model in
    both directions to check whether one contradicts the other.
  - Weight detected contradictions by source reliability (e.g. a document
    marked authoritative outweighs one marked draft/unverified — exact
    reliability scoring TBD when implemented).
  - Surface conflicts to the generation step instead of silently picking
    one passage's version of the facts — the answer should say "Document
    A states X; Document B states Y" rather than just choosing one.

Model choice for the real implementation: a small local NLI cross-encoder
(e.g. `cross-encoder/nli-deberta-v3-xsmall`, ~280MB, runs on CPU) —
free, local, no API cost, consistent with the rest of the stack.

Current state: scaffolding. `detect_conflicts` is a naive baseline — it
always returns no conflicts, so generation proceeds exactly as it does
today (silently trusting the top passage). This is the "without CDCR"
ablation condition.
"""

from dataclasses import dataclass
from typing import List
from app.modules.types import Passage, ConflictPair


@dataclass
class ConflictResolver:
    confidence_threshold: float = 0.75

    def detect_conflicts(self, passages: List[Passage]) -> List[ConflictPair]:
        """
        TODO(real implementation): for each passage pair, run the NLI
        model bidirectionally (A→B and B→A), flag as CONTRADICTION if
        either direction crosses confidence_threshold, and attach
        source-reliability weights so the generation step can decide how
        to present the conflict.

        Naive baseline (current): no NLI pass — always returns an empty
        list, i.e. no conflicts are ever surfaced.
        """
        return []
