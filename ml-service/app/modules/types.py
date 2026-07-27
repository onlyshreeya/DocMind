"""
Shared types for the 4-module pipeline (CSM, EACG, CBA, CDCR).

These are the contracts every module reads/writes — defined once so the
modules can be implemented and swapped independently without touching
each other's code.
"""

from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum


@dataclass
class Entity:
    text: str
    label: str  # e.g. "PERSON", "ORG", "DATE" — placeholder tagset until real NER is wired in
    salience: float = 1.0


@dataclass
class MemoryTurn:
    query: str
    answer: str
    entities: List[Entity] = field(default_factory=list)


@dataclass
class Passage:
    id: str
    text: str
    source_document: str
    chunk_index: int
    embedding: Optional[List[float]] = None
    entities: List[Entity] = field(default_factory=list)
    relevance_score: float = 0.0  # from initial retrieval, before CBA/EACG re-weighting


@dataclass
class GraphEdge:
    source_id: str
    target_id: str
    weight: float
    shared_entities: List[str] = field(default_factory=list)


class ConflictType(str, Enum):
    CONTRADICTION = "contradiction"
    ENTAILMENT = "entailment"  # not a conflict, but useful for the same NLI pass
    NEUTRAL = "neutral"


@dataclass
class ConflictPair:
    passage_id_a: str
    passage_id_b: str
    conflict_type: ConflictType
    confidence: float
    source_reliability_a: float = 1.0
    source_reliability_b: float = 1.0
