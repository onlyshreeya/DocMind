"""
Module 3: Context-Budget Allocator (CBA)

Intended algorithm (per the manuscript):
  - Objective: f(S) = relevance(S) + lambda1 * facility_location(S)
                       + lambda2 * entity_coverage(S)
    where S is a selected subset of candidate passages, subject to
    sum(tokens(S)) <= budget.
  - relevance(S): sum of each passage's retrieval relevance score.
  - facility_location(S): standard submodular coverage term — for every
    candidate passage, its similarity to the *closest* passage already in
    S (diminishing returns as similar passages get added).
  - entity_coverage(S): fraction/count of distinct salient entities
    (from CSM) covered by passages in S.
  - Solved via accelerated (lazy) greedy: exploit submodularity so that
    marginal gains only shrink as S grows, letting a priority queue skip
    re-scoring most candidates each round instead of a full rescan.

Current state: scaffolding. `select` is a naive baseline — greedy
truncation by relevance score alone, no diversity or entity-coverage
term. This is the "without CBA" (relevance-only selection) ablation
condition.
"""

from dataclasses import dataclass
from typing import List
from app.modules.types import Passage


def estimate_tokens(text: str) -> int:
    """Rough token estimate (chars/4) — good enough for budget bookkeeping
    without pulling in a tokenizer dependency. Swap for a real tokenizer
    count if budget precision matters later."""
    return max(1, len(text) // 4)


@dataclass
class ContextBudgetAllocator:
    lambda1_facility_location: float = 0.5
    lambda2_entity_coverage: float = 0.3

    def select(self, candidates: List[Passage], budget_tokens: int) -> List[Passage]:
        """
        TODO(real implementation): implement the submodular objective
        above and solve with lazy/accelerated greedy — maintain a max-heap
        of (upper-bound marginal gain, passage), pop the top, re-score
        only that one (since submodularity guarantees its true marginal
        gain can only have gone down), and re-insert if it's no longer
        the max. Repeat until budget is exhausted.

        Naive baseline (current): sort by relevance_score descending,
        greedily add passages until the token budget is used up. No
        facility-location or entity-coverage term.
        """
        selected: List[Passage] = []
        used = 0
        for p in sorted(candidates, key=lambda c: -c.relevance_score):
            cost = estimate_tokens(p.text)
            if used + cost > budget_tokens:
                continue
            selected.append(p)
            used += cost
        return selected
