
import json
import os
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

PROJECT_DIR = Path(__file__).resolve().parents[3]
GRAPH_DIR = PROJECT_DIR / "storage" / "knowledge_graph"
GRAPH_FILE = GRAPH_DIR / "graph.json"


def empty_graph():
    return {
        "version": 1,
        "entities": {},
        "mentions": [],
        "edges": [],
    }


def load_graph():
    GRAPH_DIR.mkdir(parents=True, exist_ok=True)

    if not GRAPH_FILE.exists():
        return empty_graph()

    try:
        with GRAPH_FILE.open("r", encoding="utf-8") as file:
            graph = json.load(file)

        graph.setdefault("version", 1)
        graph.setdefault("entities", {})
        graph.setdefault("mentions", [])
        graph.setdefault("edges", [])
        return graph

    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(f"Could not read graph: {error}")


def save_graph(graph):
    GRAPH_DIR.mkdir(parents=True, exist_ok=True)
    temporary_file = GRAPH_FILE.with_suffix(".tmp")

    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(graph, file, indent=2, ensure_ascii=False)

    os.replace(temporary_file, GRAPH_FILE)


def _stable_mention_id(entity_id, document_id, chunk_id, start, end):
    identity = f"{entity_id}:{document_id}:{chunk_id}:{start}:{end}"
    return str(uuid5(NAMESPACE_URL, identity))


def _rebuild_entities(graph):
    entities = {}

    for mention in graph["mentions"]:
        entity_id = mention["entity_id"]

        if entity_id not in entities:
            entities[entity_id] = {
                "entity_id": entity_id,
                "entity_type": mention["entity_type"],
                "canonical_name": mention["canonical_name"],
                "aliases": [],
                "mention_count": 0,
                "document_ids": [],
            }

        entity = entities[entity_id]
        entity["mention_count"] += 1

        display_name = mention["display_name"]

        if (
            display_name != entity["canonical_name"]
            and display_name not in entity["aliases"]
        ):
            entity["aliases"].append(display_name)

        if mention["document_id"] not in entity["document_ids"]:
            entity["document_ids"].append(mention["document_id"])

    graph["entities"] = entities


def add_document_mentions(document_id, chunk_mentions):
    graph = load_graph()

    # Replace previous mentions from this document.
    graph["mentions"] = [
        mention
        for mention in graph["mentions"]
        if mention["document_id"] != document_id
    ]

    inserted_count = 0

    for item in chunk_mentions:
        chunk = item["chunk"]
        text = chunk.get("text", "")
        chunk_id = chunk.get("chunk_id") or chunk.get("id")

        if not chunk_id:
            raise ValueError("Chunk is missing chunk_id.")

        metadata = chunk.get("metadata") or {}

        for entity in item["entities"]:
            start = entity["start_offset"]
            end = entity["end_offset"]

            evidence_start = max(0, start - 100)
            evidence_end = min(len(text), end + 100)

            mention_id = _stable_mention_id(
                entity["entity_id"],
                document_id,
                chunk_id,
                start,
                end,
            )

            graph["mentions"].append({
                "mention_id": mention_id,
                "entity_id": entity["entity_id"],
                "entity_type": entity["entity_type"],
                "canonical_name": entity["canonical_name"],
                "display_name": entity["display_name"],
                "document_id": document_id,
                "chunk_id": chunk_id,
                "parent_chunk_id": (
                    chunk.get("parent_chunk_id")
                    or metadata.get("parent_chunk_id")
                ),
                "section": chunk.get("section") or metadata.get("section"),
                "page_start": (
                    chunk.get("page_start") or metadata.get("page_start")
                ),
                "page_end": (
                    chunk.get("page_end") or metadata.get("page_end")
                ),
                "source_filename": (
                    chunk.get("source_filename")
                    or metadata.get("source_filename")
                ),
                "start_offset": start,
                "end_offset": end,
                "evidence_text": text[evidence_start:evidence_end],
            })

            inserted_count += 1

    _rebuild_entities(graph)

    graph["edges"] = [
        {
            "edge_id": mention["mention_id"],
            "source": mention["entity_id"],
            "target": mention["chunk_id"],
            "relationship": "MENTIONED_IN",
            "document_id": mention["document_id"],
        }
        for mention in graph["mentions"]
    ]

    save_graph(graph)

    return {
        "entity_count": len(graph["entities"]),
        "mention_count": inserted_count,
        "total_graph_mentions": len(graph["mentions"]),
        "graph_path": str(GRAPH_FILE),
    }


def get_all_entities(entity_type=None):
    graph = load_graph()
    entities = list(graph["entities"].values())

    if entity_type:
        entities = [
            entity for entity in entities
            if entity["entity_type"] == entity_type.upper()
        ]

    return sorted(
        entities,
        key=lambda item: item["mention_count"],
        reverse=True,
    )


def expand_entity(entity_id, graph=None, document_ids=None):
    graph = graph if graph is not None else load_graph()
    entity = graph["entities"].get(entity_id)

    if not entity:
        return None

    mentions = [
        mention for mention in graph["mentions"]
        if mention["entity_id"] == entity_id
        and (document_ids is None or mention.get("document_id") in document_ids)
    ]

    documents = {}

    for mention in mentions:
        document_id = mention["document_id"]

        if document_id not in documents:
            documents[document_id] = {
                "document_id": document_id,
                "source_filename": mention.get("source_filename"),
                "mentions": [],
            }

        documents[document_id]["mentions"].append({
            "chunk_id": mention["chunk_id"],
            "section": mention.get("section"),
            "page_start": mention.get("page_start"),
            "page_end": mention.get("page_end"),
            "evidence_text": mention.get("evidence_text"),
        })

    return {
        "entity": entity,
        "connected_document_count": len(documents),
        "documents": list(documents.values()),
        "total_evidence_mentions": len(mentions),
    }


def get_cross_document_entities(min_documents=2):
    graph = load_graph()
    results = []

    for entity in graph["entities"].values():
        document_ids = entity.get("document_ids", [])

        if len(document_ids) >= min_documents:
            results.append({
                **entity,
                "connected_document_count": len(document_ids),
            })

    return sorted(
        results,
        key=lambda item: item["connected_document_count"],
        reverse=True,
    )
