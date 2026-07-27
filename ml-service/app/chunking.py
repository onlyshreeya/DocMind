"""
Adaptive chunking: split on the most structurally meaningful boundary
available (clause/section headers, paragraphs) before falling back to
sentence splits, instead of naive fixed-size windows.
"""

import re
from dataclasses import dataclass
from typing import List, Optional

from app.domains import DomainProfile
from app.parsing import page_for_offset


@dataclass
class Chunk:
    text: str
    index: int
    char_start: int
    char_end: int
    page: Optional[int] = None


def _split_on_pattern(text: str, pattern: str) -> List[str]:
    parts = re.split(pattern, text)
    return [p for p in parts if p and p.strip()]


def adaptive_chunk(text: str, profile: DomainProfile, page_offsets: List[int] = None) -> List[Chunk]:
    page_offsets = page_offsets or []
    cfg = profile.chunking
    target = cfg.target_chunk_size
    overlap = cfg.chunk_overlap

    segments = [text]
    for pattern in cfg.split_priority:
        candidate = _split_on_pattern(text, pattern)
        if len(candidate) > 1:
            avg_len = sum(len(c) for c in candidate) / len(candidate)
            if avg_len <= target * 2.5:
                segments = candidate
                break

    chunks: List[Chunk] = []
    buffer = ""
    cursor = 0
    idx = 0

    for seg in segments:
        if len(buffer) + len(seg) <= target or not buffer:
            buffer += ("\n" if buffer else "") + seg
        else:
            start = cursor
            end = start + len(buffer)
            chunks.append(Chunk(
                text=buffer, index=idx, char_start=start, char_end=end,
                page=page_for_offset(start, page_offsets),
            ))
            idx += 1
            tail = buffer[-overlap:] if overlap < len(buffer) else buffer
            cursor = end - len(tail)
            buffer = tail + "\n" + seg

    if buffer.strip():
        start = cursor
        end = start + len(buffer)
        chunks.append(Chunk(
            text=buffer, index=idx, char_start=start, char_end=end,
            page=page_for_offset(start, page_offsets),
        ))

    return chunks