"""
Text extraction. For PDFs, also returns the character offset where each
page begins, so downstream chunking can tell which page a given chunk of
text came from — that's what lets the frontend link a citation straight
to the right page in the original PDF.

For DOCX/TXT/CSV there's no meaningful "page" concept, so page_offsets is
just empty and chunks from those files simply won't have a page number.
"""

import io
from dataclasses import dataclass
from typing import List

import pandas as pd
from pypdf import PdfReader
from docx import Document as DocxDocument


@dataclass
class ExtractedText:
    text: str
    page_offsets: List[int]  # char index in `text` where each page starts (empty if N/A)


def extract_text(filename: str, file_bytes: bytes) -> ExtractedText:
    ext = filename.lower().rsplit(".", 1)[-1]

    if ext == "pdf":
        reader = PdfReader(io.BytesIO(file_bytes))
        parts = []
        offsets = []
        cursor = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            offsets.append(cursor)
            parts.append(page_text)
            cursor += len(page_text) + 2  # +2 for the "\n\n" joiner below
        return ExtractedText(text="\n\n".join(parts), page_offsets=offsets)

    if ext == "docx":
        doc = DocxDocument(io.BytesIO(file_bytes))
        text = "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return ExtractedText(text=text, page_offsets=[])

    if ext == "txt":
        return ExtractedText(text=file_bytes.decode("utf-8", errors="ignore"), page_offsets=[])

    if ext == "csv":
        df = pd.read_csv(io.BytesIO(file_bytes))
        return ExtractedText(text=df.to_string(index=False), page_offsets=[])

    raise ValueError(f"Unsupported file type: .{ext}")


def page_for_offset(char_offset: int, page_offsets: List[int]) -> int | None:
    """1-indexed page number containing char_offset, or None if unavailable."""
    if not page_offsets:
        return None
    page = 1
    for i, start in enumerate(page_offsets):
        if char_offset >= start:
            page = i + 1
        else:
            break
    return page