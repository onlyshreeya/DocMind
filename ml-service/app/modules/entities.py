"""
Naive entity extraction — a capitalized-word-sequence heuristic.

This is intentionally simple. It's not the research contribution; it's a
stand-in so CSM and EACG have something to key off of today. Swap this for
a real NER model (spaCy's en_core_web_sm is the natural choice — small,
free, local, no API cost) when we implement those modules for real.
"""

import re
from typing import List
from app.modules.types import Entity

_CAP_PHRASE = re.compile(r"\b([A-Z][a-zA-Z0-9]*(?:\s+[A-Z][a-zA-Z0-9]*)*)\b")
_STOPWORDS_AT_START = {"The", "This", "That", "These", "Those", "A", "An", "It"}


def extract_entities(text: str) -> List[Entity]:
    seen = {}
    for match in _CAP_PHRASE.finditer(text):
        phrase = match.group(1).strip()
        words = phrase.split()
        if words and words[0] in _STOPWORDS_AT_START and len(words) == 1:
            continue
        if len(phrase) < 3:
            continue
        seen[phrase] = seen.get(phrase, 0) + 1

    return [
        Entity(text=phrase, label="UNTYPED", salience=1.0)
        for phrase, _count in sorted(seen.items(), key=lambda kv: -kv[1])
    ]
