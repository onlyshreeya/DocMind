from app.services.graph_store import get_cross_document_entities
import json
from pathlib import Path

from app.research_modules.entity_extractor import extract_entities
from app.services.graph_store import (
    add_document_mentions,
    expand_entity,
    get_all_entities,
)

PROJECT_DIR = Path(__file__).resolve().parents[3]
PROCESSED_DIR = PROJECT_DIR / "storage" / "processed"


def process_document_graph(document_id: str):
    safe_id = Path(document_id).name

    if safe_id != document_id or not safe_id:
        raise ValueError("Invalid document ID.")

    chunks_file = PROCESSED_DIR / f"{safe_id}_chunks.json"

    if not chunks_file.exists():
        raise FileNotFoundError(
            f"Chunk data not found for document: {safe_id}"
        )

    with chunks_file.open("r", encoding="utf-8") as file:
        chunk_data = json.load(file)

    if isinstance(chunk_data, list):
        chunks = chunk_data
    else:
        chunks = chunk_data.get("chunks", [])

    if not chunks:
        raise ValueError(
            "No child chunks were found. Run the document pipeline first."
        )

    chunk_mentions = []
    extracted_mention_count = 0

    for chunk in chunks:
        text = chunk.get("text", "")
        entities = extract_entities(text)

        chunk_mentions.append({
            "chunk": chunk,
            "entities": entities,
        })

        extracted_mention_count += len(entities)

    graph_result = add_document_mentions(
        document_id=safe_id,
        chunk_mentions=chunk_mentions,
    )

    return {
        "status": "success",
        "document_id": safe_id,
        "processed_chunk_count": len(chunks),
        "extracted_mention_count": extracted_mention_count,
        "document_entity_count": len({
            entity["entity_id"]
            for item in chunk_mentions
            for entity in item["entities"]
        }),
        **graph_result,
    }


def list_graph_entities(entity_type=None):
    return get_all_entities(entity_type)


def get_entity_evidence(entity_id: str):
    return expand_entity(entity_id)
def find_cross_document_connections(min_documents=2):
    return get_cross_document_entities(min_documents)