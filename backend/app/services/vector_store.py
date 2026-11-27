
import json
import time
from pathlib import Path

import chromadb
from app.retrieval.hybrid_retriever import (
    bm25_scores,
    reciprocal_rank_fusion,
)

from app.services.embedding_service import (
    generate_embeddings,
    generate_query_embedding,
)

PROJECT_DIR = Path(__file__).resolve().parents[3]
CHROMA_DIR = PROJECT_DIR / "storage" / "chroma"

CHROMA_DIR.mkdir(parents=True, exist_ok=True)

client = chromadb.PersistentClient(path=str(CHROMA_DIR))

collection = client.get_or_create_collection(
    name="docmind_evidence",
    metadata={"hnsw:space": "cosine"},
)


def _registered_document_ids() -> list[str]:
    """Restrict search to documents present in the active library registry.

    Old validation indexes can remain in Chroma after their library records
    were removed. Requiring a registry record prevents those orphaned vectors
    from leaking into ordinary questions while retaining multi-document RAG.
    """
    registry = PROJECT_DIR / "storage" / "documents.json"
    try:
        documents = json.loads(registry.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [
        str(item["id"]) for item in documents
        if item.get("id") and item.get("status") not in {"failed", "deleted"}
    ]


def index_chunks(chunks: list[dict], progress_callback=None) -> dict:
    if not chunks:
        return {"indexed_count": 0, "message": "No chunks to index"}

    valid_chunks = [
        chunk for chunk in chunks
        if chunk.get("text", "").strip()
    ]

    if not valid_chunks:
        return {"indexed_count": 0, "message": "No valid text found"}

    texts = [chunk["text"] for chunk in valid_chunks]
    if progress_callback:
        progress_callback({"stage": "embedding", "status": "running"})
    embeddings = generate_embeddings(texts)
    if progress_callback:
        progress_callback({"stage": "embedding", "status": "completed"})

    ids = [chunk["chunk_id"] for chunk in valid_chunks]

    metadatas = []

    for chunk in valid_chunks:
        metadatas.append({
            "document_id": str(chunk.get("document_id", "")),
            "parent_chunk_id": str(chunk.get("parent_chunk_id") or ""),
            "section": str(chunk.get("section", "General")),
            "chunk_index": int(chunk.get("chunk_index", 0)),
            "char_count": int(chunk.get("char_count", 0)),
            "token_count_estimate": int(
                chunk.get("token_count_estimate", 0)
            ),
            "page_start": int(chunk.get("page_start") or 0),
            "page_end": int(chunk.get("page_end") or 0),
            "source_filename": str(
                chunk.get("source_filename") or ""
            ),
            "source_filenames": json.dumps(
                chunk.get("source_filenames", [])
            ),
            "source_images": json.dumps(
                chunk.get("source_images", [])
            ),
            "extraction_methods": json.dumps(
                chunk.get("extraction_methods", [])
            ),
            "element_ids": json.dumps(
                chunk.get("element_ids", [])
            ),
            "source_spans": json.dumps(
                chunk.get("source_spans", []),
                ensure_ascii=False,
            ),
            
        })
        
    # Remove previously indexed chunks for this document.
    # This prevents duplicate records when a document is reprocessed.

    document_ids = {
        chunk.get("document_id")
        for chunk in chunks
        if chunk.get("document_id")
    }

    if len(document_ids) != 1:
        raise ValueError(
            "Expected chunks from exactly one document."
        )

    document_id = next(iter(document_ids))

    if progress_callback:
        progress_callback({"stage": "vector_indexing", "status": "running"})
    collection.delete(
        where={"document_id": document_id}
    )

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )
    if progress_callback:
        progress_callback({"stage": "vector_indexing", "status": "completed"})

    return {
        "indexed_count": len(valid_chunks),
        "collection": "docmind_evidence",
        "embedding_model": "all-MiniLM-L6-v2",
        "embedding_dimensions": len(embeddings[0]),
    }


def search_chunks(
    query: str,
    document_id: str | None = None,
    top_k: int = 5,
) -> dict:
    if not query.strip():
        raise ValueError("Search query cannot be empty")

    if collection.count() == 0:
        return {"results": [], "message": "No indexed evidence available"}

    query_embedding = generate_query_embedding(query)

    where = {"document_id": document_id} if document_id else None

    result = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, collection.count()),
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    matches = []

    for index, text in enumerate(result["documents"][0]):
        metadata = result["metadatas"][0][index]
        distance = result["distances"][0][index]

        matches.append({
            "text": text,
            "metadata": metadata,
            "distance": distance,
            "similarity": round(1 - distance, 4),
        })

    return {
        "query": query,
        "result_count": len(matches),
        "results": matches,
    }


def hybrid_search(
    query: str,
    document_id: str | None = None,
    top_k: int = 5,
    dense_weight: float = 1.0,
    lexical_weight: float = 1.0,
    document_ids: list[str] | None = None,
) -> dict:
    """
    Combine dense retrieval and BM25 using RRF.
    Supports filtering by one or multiple documents.
    """
    if not query or not query.strip():
        raise ValueError("Search query cannot be empty")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    if document_id and document_ids:
        raise ValueError("Use document_id or document_ids, not both")

    if document_ids is not None:
        document_ids = list(dict.fromkeys(
            str(item).strip() for item in document_ids if str(item).strip()
        ))
        if not document_ids:
            return {"query": query, "result_count": 0, "results": [],
                    "retrieval_method": "hybrid_dense_bm25_rrf",
                    "diagnostics": {"query_embedding_generation_seconds": 0.0,
                                    "chromadb_dense_retrieval_seconds": 0.0,
                                    "bm25_lexical_retrieval_seconds": 0.0,
                                    "hybrid_result_fusion_seconds": 0.0}}

    if document_ids:
        where = {"document_id": {"$in": document_ids}}
    elif document_id:
        where = {"document_id": document_id}
    else:
        active_ids = _registered_document_ids()
        if not active_ids:
            return {"query": query, "result_count": 0, "results": [],
                    "retrieval_method": "hybrid_dense_bm25_rrf"}
        where = {"document_id": {"$in": active_ids}}

    corpus = collection.get(
        where=where,
        include=["documents", "metadatas"],
    )

    ids = corpus.get("ids", [])
    documents = corpus.get("documents") or []
    metadatas = corpus.get("metadatas") or []

    if not ids:
        return {
            "query": query,
            "result_count": 0,
            "results": [],
            "retrieval_method": "hybrid_dense_bm25_rrf",
        }

    query_embedding_started = time.perf_counter()
    query_embedding = generate_query_embedding(query)
    query_embedding_seconds = time.perf_counter() - query_embedding_started

    dense_started = time.perf_counter()
    dense_result = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(max(top_k * 3, 10), len(ids)),
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    dense_retrieval_seconds = time.perf_counter() - dense_started

    dense_ids = (
        dense_result.get("ids", [[]])[0]
        if dense_result.get("ids")
        else []
    )

    dense_distances = (
        dense_result.get("distances", [[]])[0]
        if dense_result.get("distances")
        else []
    )

    dense_distance_map = dict(zip(dense_ids, dense_distances))

    # Body and section-aware BM25 scoring.
    lexical_started = time.perf_counter()
    body_scores = bm25_scores(query, documents)

    section_documents = [
        metadata.get("section", "")
        for metadata in metadatas
    ]

    section_scores = bm25_scores(query, section_documents)

    lexical_scores = [
        body_score + (2.0 * section_score)
        for body_score, section_score in zip(
            body_scores, section_scores
        )
    ]

    lexical_pairs = [
        (ids[index], lexical_scores[index])
        for index in range(len(ids))
        if lexical_scores[index] > 0
    ]

    lexical_pairs.sort(key=lambda item: item[1], reverse=True)
    lexical_ids = [item_id for item_id, _ in lexical_pairs]
    lexical_score_map = dict(lexical_pairs)
    bm25_lexical_seconds = time.perf_counter() - lexical_started

    # Reciprocal Rank Fusion.
    fusion_started = time.perf_counter()
    weighted_scores = {}

    for rank, item_id in enumerate(dense_ids, start=1):
        weighted_scores[item_id] = (
            weighted_scores.get(item_id, 0.0)
            + dense_weight / (60 + rank)
        )

    for rank, item_id in enumerate(lexical_ids, start=1):
        weighted_scores[item_id] = (
            weighted_scores.get(item_id, 0.0)
            + lexical_weight / (60 + rank)
        )

    records = {
        item_id: {
            "text": documents[index],
            "metadata": metadatas[index] or {},
        }
        for index, item_id in enumerate(ids)
    }

    ranked_ids = sorted(
        weighted_scores,
        key=weighted_scores.get,
        reverse=True,
    )[:top_k]

    results = []

    for item_id in ranked_ids:
        record = records[item_id]

        sources = []

        if item_id in dense_distance_map:
            sources.append("dense")

        if item_id in lexical_score_map:
            sources.append("bm25")

        results.append({
            "chunk_id": item_id,
            "text": record["text"],
            "metadata": record["metadata"],
            "hybrid_score": round(weighted_scores[item_id], 6),
            "dense_distance": dense_distance_map.get(item_id),
            "bm25_score": round(
                lexical_score_map.get(item_id, 0.0), 6
            ),
            "retrieval_sources": sources,
        })

    return {
        "query": query,
        "result_count": len(results),
        "retrieval_method": "hybrid_dense_bm25_rrf",
        "results": results,
        "diagnostics": {
            "query_embedding_generation_seconds": query_embedding_seconds,
            "chromadb_dense_retrieval_seconds": dense_retrieval_seconds,
            "bm25_lexical_retrieval_seconds": bm25_lexical_seconds,
            "hybrid_result_fusion_seconds": time.perf_counter() - fusion_started,
        },
    }
