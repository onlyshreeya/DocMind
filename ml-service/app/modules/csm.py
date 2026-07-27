"""
Module 1: Conversational State Memory (CSM)

Intended algorithm (per the manuscript):
  - Track entities mentioned across turns, each with a salience score.
  - On each new turn, salience of entities NOT mentioned decays geometrically:
        salience_t = salience_{t-1} * gamma        (gamma in (0, 1))
    entities mentioned in the current turn get boosted back toward 1.0.
  - When a follow-up query is ambiguous/context-dependent (pronouns, ellipsis,
    "the second one", etc.), reformulate it into a self-contained query using
    the highest-salience entities as context.

Current state: scaffolding. `reformulate_query` is a naive baseline (returns
the query unchanged) so the pipeline runs end-to-end today. This IS the
"without CSM" ablation condition — keep it as-is even after the real version
is built, so the two can be compared directly.
"""

from dataclasses import dataclass, field
from typing import List, Dict
from app.modules.types import Entity, MemoryTurn
from app.modules.entities import extract_entities


@dataclass
class ConversationalStateMemory:
    decay_gamma: float = 0.85
    salience_floor: float = 0.05  # entities below this are considered forgotten
    history: List[MemoryTurn] = field(default_factory=list)
    entity_salience: Dict[str, float] = field(default_factory=dict)

    def add_turn(self, query: str, answer: str) -> MemoryTurn:
        """Record a turn and update entity salience (decay + boost)."""
        mentioned = extract_entities(f"{query} {answer}")
        mentioned_texts = {e.text for e in mentioned}

        # decay everything currently tracked
        for key in list(self.entity_salience.keys()):
            decayed = self.entity_salience[key] * self.decay_gamma
            if decayed < self.salience_floor:
                del self.entity_salience[key]
            else:
                self.entity_salience[key] = decayed

        # boost entities mentioned this turn
        for text in mentioned_texts:
            self.entity_salience[text] = 1.0

        turn = MemoryTurn(query=query, answer=answer, entities=mentioned)
        self.history.append(turn)
        return turn

    def top_salient_entities(self, k: int = 5) -> List[Entity]:
        ranked = sorted(self.entity_salience.items(), key=lambda kv: -kv[1])[:k]
        return [Entity(text=text, label="UNTYPED", salience=score) for text, score in ranked]

    def reformulate_query(self, query: str) -> str:
        """
        TODO(real implementation): detect context-dependence (pronouns,
        definite references, ellipsis) and rewrite `query` into a
        self-contained form using top_salient_entities() as context —
        likely via a small prompt to the generation LLM, conditioned on
        recent history.

        Naive baseline (current): pass the query through unchanged.
        """
        return query
