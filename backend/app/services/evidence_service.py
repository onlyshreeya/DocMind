import json
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[3]
PROCESSED_DIR = PROJECT_DIR / "storage" / "processed"


def load_unified_document(document_id: str) -> dict:
    """Load the unified evidence representation for a document."""

    safe_id = Path(document_id).name

    if safe_id != document_id or not safe_id:
        raise ValueError("Invalid document ID.")

    unified_path = PROCESSED_DIR / f"{safe_id}_unified.json"

    if not unified_path.exists():
        raise FileNotFoundError(
            f"Unified document not found: {safe_id}"
        )

    return json.loads(
        unified_path.read_text(encoding="utf-8")
    )


def parse_source_spans(value) -> list[dict]:
    """Normalize source spans from ChromaDB metadata."""

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []

    return value if isinstance(value, list) else []


def resolve_chunk_evidence(chunk: dict) -> dict:
    """
    Resolve a retrieved chunk to its original extracted evidence.

    Uses document_id and element_id to locate the original
    unified elements and restores their source provenance.
    """

    if not isinstance(chunk, dict):
        raise ValueError("Chunk must be a dictionary.")

    metadata = chunk.get("metadata") or {}
    document_id = metadata.get("document_id")

    if not document_id:
        raise ValueError("Chunk metadata has no document_id.")

    source_spans = parse_source_spans(
        metadata.get("source_spans", [])
    )

    if not source_spans:
        return {
            "chunk_id": chunk.get("chunk_id"),
            "document_id": document_id,
            "source_filename": metadata.get("source_filename"),
            "evidence_count": 0,
            "evidence": [],
            "message": "No source spans available for this chunk.",
        }

    unified_document = load_unified_document(document_id)

    elements = unified_document.get("elements", [])

    elements_by_id = {
        element.get("element_id"): element
        for element in elements
        if element.get("element_id")
    }

    evidence = []

    for span in source_spans:
        element_id = span.get("element_id")
        original = elements_by_id.get(element_id)

        if original is None:
            evidence.append({
                "element_id": element_id,
                "resolved": False,
                "source_filename": span.get("source_filename")
                or metadata.get("source_filename"),
                "page_number": span.get("page_number"),
                "coordinates": span.get("coordinates"),
                "source_image": span.get("source_image"),
                "image_index": span.get("image_index"),
            })
            continue

        evidence.append({
            "element_id": element_id,
            "resolved": True,
            "text": original.get("text", ""),
            "source_filename": (
                original.get("source_filename")
                or span.get("source_filename")
                or unified_document.get("filename")
            ),
            "page_number": (
                original.get("page_number")
                if original.get("page_number") is not None
                else span.get("page_number")
            ),
            "coordinates": (
                original.get("coordinates")
                or span.get("coordinates")
            ),
            "source_image": (
                original.get("source_image")
                or span.get("source_image")
            ),
            "image_index": (
                original.get("image_index")
                if original.get("image_index") is not None
                else span.get("image_index")
            ),
            "extraction_method": (
                original.get("extraction_method")
                or span.get("extraction_method")
            ),
            "confidence": original.get("confidence"),
            "start_offset": span.get("start_offset"),
            "end_offset": span.get("end_offset"),
            "combined_start_offset": span.get(
                "combined_start_offset"
            ),
            "combined_end_offset": span.get(
                "combined_end_offset"
            ),
        })

    resolved_count = sum(
        1 for item in evidence if item["resolved"]
    )

    return {
        "chunk_id": chunk.get("chunk_id"),
        "parent_chunk_id": metadata.get("parent_chunk_id"),
        "document_id": document_id,
        "source_filename": (
            metadata.get("source_filename")
            or unified_document.get("filename")
        ),
        "chunk_text": chunk.get("text", ""),
        "evidence_count": len(evidence),
        "resolved_count": resolved_count,
        "evidence": evidence,
    }
