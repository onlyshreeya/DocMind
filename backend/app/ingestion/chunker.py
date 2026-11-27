
import re
import uuid
import math
from typing import Any

# DocMind parent-child chunking configuration
PARENT_TARGET_CHARS = 3000
CHILD_TARGET_CHARS = 1000
CHILD_MIN_CHARS = 400


KNOWN_HEADINGS = {
    "internship letter",
    "internship details",
    "responsibilities",
    "terms and conditions",
    "acceptance",
    "introduction",
    "abstract",
    "literature review",
    "methodology",
    "results",
    "discussion",
    "conclusion",
    "references",
    "appendix",
}


def clean_text(text: str) -> str:
    """Normalize whitespace while preserving paragraph content."""
    text = str(text or "").replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    return text.strip()


def is_heading(element: dict) -> bool:
    """Identify genuine section headings without trusting parser labels alone."""
    text = clean_text(element.get("text", ""))
    element_type = element.get("element_type", "")

    if not text or len(text) > 100:
        return False

    normalized = text.rstrip(":").strip()
    lowered = normalized.lower()

    if lowered in KNOWN_HEADINGS:
        return True

    # Reject sentence fragments and metadata fields.
    if any(char in normalized for char in [".", ",", ";", "?"]):
        return False

    if ":" in normalized:
        return False

    # Numbered section headings, but not numbered legal clauses.
    if re.match(
        r"^\d+(?:\.\d+)*\.?\s+(Introduction|Methodology|Results|Discussion|Conclusion)$",
        normalized,
        re.IGNORECASE,
    ):
        return True

    # All-uppercase headings are often reliable structural signals.
    if (
        element_type == "Title"
        and len(normalized.split()) <= 8
        and normalized.isupper()
    ):
        return True

    return False


def is_list_item(text: str) -> bool:
    return bool(
        re.match(r"^(?:\d+[.)]|[-*•])\s+", text.strip())
    )


def is_metadata_field(text: str) -> bool:
    """Keep fields such as 'Position: AI Engineer Intern' separate."""
    return bool(
        re.match(
            r"^[A-Za-z][A-Za-z /()_-]{1,30}:\s+\S",
            text.strip()
        )
    )


def should_merge(previous: str, current: str) -> bool:
    """Join parser fragments that belong to the same logical paragraph."""
    if not previous or not current:
        return False

    if is_list_item(current):
        return False

    if is_metadata_field(previous) or is_metadata_field(current):
        return False

    # A new sentence or completed paragraph should remain separate.
    if previous.rstrip().endswith((".", "!", "?", ":")):
        return False

    # Commas and incomplete sentence endings usually indicate continuation.
    return True


def build_sections(elements: list[dict]) -> list[dict]:
    """Create sections and reconstruct paragraphs from parser elements."""
    sections = []
    current_section = {
        "section": "General",
        "paragraphs": [],
    }

    for original in elements:
        element = dict(original)
        text = clean_text(element.get("text", ""))

        if not text:
            continue

        if is_heading(element):
            if current_section["paragraphs"]:
                sections.append(current_section)

            current_section = {
                "section": text.rstrip(":"),
                "paragraphs": [],
            }
            continue

        span = {
            "element_id": element.get("element_id"),
            "start_offset": 0,
            "end_offset": len(text),
            "page_number": element.get("page_number"),
            "coordinates": element.get("coordinates"),
            "source_filename": element.get("source_filename"),
            "source_image": element.get("source_image"),
            "image_index": element.get("image_index"),
            "extraction_method": element.get("extraction_method"),
            "confidence": element.get("confidence"),
        }

        if (
            current_section["paragraphs"]
            and should_merge(
                current_section["paragraphs"][-1]["text"],
                text,
            )
        ):
            paragraph = current_section["paragraphs"][-1]
            offset = len(paragraph["text"]) + 1

            paragraph["text"] += " " + text
            span["start_offset"] = 0
            span["combined_start_offset"] = offset
            span["combined_end_offset"] = offset + len(text)
            paragraph["source_spans"].append(span)
            paragraph["element_ids"].append(element.get("element_id"))
        else:
            current_section["paragraphs"].append({
                "text": text,
                "element_ids": [element.get("element_id")],
                "source_spans": [span],
                "page_number": element.get("page_number"),
                "source_filename": element.get("source_filename"),
            })

    if current_section["paragraphs"]:
        sections.append(current_section)

    return sections


def split_oversized_paragraph(paragraph: dict, max_chars: int) -> list[dict]:
    """Split exceptionally long paragraphs at sentence or word boundaries."""
    text = paragraph["text"]

    if len(text) <= max_chars:
        return [paragraph]

    sentences = re.split(r"(?<=[.!?])\s+", text)
    pieces = []
    current = ""

    for sentence in sentences:
        if len(sentence) > max_chars:
            words = sentence.split()
            for word in words:
                candidate = f"{current} {word}".strip()
                if len(candidate) > max_chars and current:
                    pieces.append(current)
                    current = word
                else:
                    current = candidate
            continue

        candidate = f"{current} {sentence}".strip()

        if len(candidate) > max_chars and current:
            pieces.append(current)
            current = sentence
        else:
            current = candidate

    if current:
        pieces.append(current)

    return [
        {
            **paragraph,
            "text": piece,
            "element_ids": list(paragraph["element_ids"]),
            "source_spans": list(paragraph["source_spans"]),
        }
        for piece in pieces
    ]


def make_record(
    text: str,
    document_id: str,
    section: str,
    paragraphs: list[dict],
    chunk_index: int,
    parent_chunk_id: str | None = None,
    source_filename: str | None = None,
) -> dict:
    element_ids = list(dict.fromkeys(
        element_id
        for paragraph in paragraphs
        for element_id in paragraph["element_ids"]
        if element_id
    ))

    source_spans = [
        span
        for paragraph in paragraphs
        for span in paragraph["source_spans"]
    ]

    source_filenames = list(dict.fromkeys(
        span.get("source_filename")
        for span in source_spans
        if span.get("source_filename")
    ))

    source_images = list(dict.fromkeys(
        span.get("source_image")
        for span in source_spans
        if span.get("source_image")
    ))

    extraction_methods = list(dict.fromkeys(
        span.get("extraction_method")
        for span in source_spans
        if span.get("extraction_method")
    ))

    pages = [
        paragraph["page_number"]
        for paragraph in paragraphs
        if paragraph.get("page_number") is not None
    ]

    return {
        "chunk_id": str(uuid.uuid4()),
        "document_id": document_id,
        "parent_chunk_id": parent_chunk_id,
        "chunk_index": chunk_index,
        "section": section,
        "text": text,
        "char_count": len(text),
        "token_count_estimate": math.ceil(len(text) / 4),
        "element_count": len(element_ids),
        "element_ids": element_ids,
        "page_start": min(pages) if pages else None,
        "page_end": max(pages) if pages else None,
        "source_filename": source_filename,
        "source_filenames": source_filenames,
        "source_images": source_images,
        "extraction_methods": extraction_methods,
        "source_spans": source_spans,
    }



def create_parent_chunks(
    sections: list[dict],
    document_id: str,
    max_chars: int,
) -> list[dict]:
    parents = []

    for section in sections:
        current = []
        current_size = 0

        for paragraph in section["paragraphs"]:
            pieces = split_oversized_paragraph(paragraph, max_chars)

            for piece in pieces:
                size = len(piece["text"])

                if current and current_size + size + 2 > max_chars:
                    text = "\n\n".join(p["text"] for p in current)
                    filename = next(
                        (p.get("source_filename") for p in current
                         if p.get("source_filename")),
                        None,
                    )
                    record = make_record(
                        text, document_id, section["section"],
                        current, len(parents), source_filename=filename
                    )
                    record["_paragraphs"] = current
                    parents.append(record)
                    current = []
                    current_size = 0

                current.append(piece)
                current_size += size + 2

        if current:
            text = "\n\n".join(p["text"] for p in current)
            filename = next(
                (p.get("source_filename") for p in current
                 if p.get("source_filename")),
                None,
            )
            record = make_record(
                text, document_id, section["section"],
                current, len(parents), source_filename=filename
            )
            record["_paragraphs"] = current
            parents.append(record)

    return parents


def create_child_chunks(
    parents: list[dict],
    sections: list[dict],
    document_id: str,
    max_chars: int,
) -> list[dict]:
    children = []

    for parent in parents:
        current = []

        def save_child(paragraphs):
            if not paragraphs:
                return

            text = "\n\n".join(p["text"] for p in paragraphs)

            children.append(make_record(
                text=text,
                document_id=document_id,
                section=parent["section"],
                paragraphs=paragraphs,
                chunk_index=len(children),
                parent_chunk_id=parent["chunk_id"],
                source_filename=parent["source_filename"],
            ))

        for paragraph in parent["_paragraphs"]:
            pieces = split_oversized_paragraph(paragraph, max_chars)

            for piece in pieces:
                candidate = "\n\n".join(
                    [p["text"] for p in current] + [piece["text"]]
                )

                if current and len(candidate) > max_chars:
                    save_child(current)
                    current = []

                current.append(piece)

        save_child(current)

    return children



def chunk_document(
    elements: list[dict],
    document_id: str,
    parent_size: int = PARENT_TARGET_CHARS,
    child_size: int = CHILD_TARGET_CHARS,
) -> dict[str, Any]:
    """Build DocMind parent sections and child retrieval evidence."""
    if not elements:
        return {"document_id": document_id, "parents": [], "chunks": []}

    if parent_size < child_size:
        raise ValueError("Parent size must be greater than or equal to child size.")

    sections = build_sections(elements)

    parents = create_parent_chunks(
        sections,
        document_id,
        parent_size,
    )

    chunks = create_child_chunks(
        parents,
        sections,
        document_id,
        child_size,
    )
    for parent in parents:
        parent.pop("_paragraphs", None)

    return {
        "document_id": document_id,
        "parent_count": len(parents),
        "chunk_count": len(chunks),
        "parent_size_chars": parent_size,
        "child_size_chars": child_size,
        "parents": parents,
        "chunks": chunks,
    }
