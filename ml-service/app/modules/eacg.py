"""
Module 2: Entity-Anchored Cross-Document Graph (EACG)

Intended algorithm (per the manuscript):
  - Build a graph where nodes are passages (chunks) and edges connect
    passages that (a) share high-salience entities AND (b) exceed a
    semantic-similarity threshold on their embeddings.
  - Edge weight = f(entity overlap, cosine similarity) — exact combination
    TBD when implemented for real.
  - Given a seed set of passages from initial retrieval, do bounded
    multi-hop traversal (e.g. 2 hops) to surface passages that don't
    directly match the query embedding but are evidentially connected —
    this is what enables multi-hop questions.

Current state: scaffolding. Graph construction is real (networkx), but
`expand` is a naive baseline — it returns the seed passages unchanged,
with no traversal. This is the "without EACG" (no multi-hop) ablation
condition.
"""

import networkx as nx
from dataclasses import dataclass, field
from typing import List, Dict
from app.modules.types import Passage, GraphEdge


@dataclass
class EntityAnchoredGraph:
    similarity_threshold: float = 0.75
    max_hops: int = 2
    graph: nx.Graph = field(default_factory=nx.Graph)
    _passages: Dict[str, Passage] = field(default_factory=dict)

    def add_passages(self, passages: List[Passage]) -> None:
        for p in passages:
            self._passages[p.id] = p
            self.graph.add_node(p.id)

    def build_edges(self, passages: List[Passage]) -> List[GraphEdge]:
        """
        TODO(real implementation): for each pair of passages, compute
        entity overlap (set intersection of Entity.text) and cosine
        similarity of Passage.embedding, combine into an edge weight,
        and add an edge if the combined score clears similarity_threshold.

        Naive baseline (current): no edges are built — the graph stays
        as isolated nodes, so `expand` below has nothing to traverse.
        """
        return []

    def expand(self, seed_passage_ids: List[str]) -> List[Passage]:
        """
        Given seed passages from initial retrieval, return the expanded
        set after bounded multi-hop traversal.

        Naive baseline (current): returns exactly the seed passages,
        unexpanded — no multi-hop evidence gathering.
        """
        return [self._passages[pid] for pid in seed_passage_ids if pid in self._passages]
