"""
Retrieval + re-ranking.

v0: semantic search only, via ChromaDB cosine similarity.
"""

from dataclasses import dataclass
from typing import List, Dict, Any, Optional

from app.embeddings import embed_texts
from app.vectorstore import query_collection


@dataclass
class RetrievedChunk:
    text: str
    source_document: str
    chunk_index: int
    score: float
    metadata: Dict[str, Any]
    page: Optional[int] = None


def retrieve(collection_id: str, query: str, k: int = 8) -> List[RetrievedChunk]:
    query_vec = embed_texts([query])[0]
    results = query_collection(collection_id, query_vec, n_results=k)

    chunks: List[RetrievedChunk] = []
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    for doc, meta, dist in zip(docs, metas, distances):
        similarity = max(0.0, 1 - dist)
        chunks.append(
            RetrievedChunk(
                text=doc,
                source_document=meta.get("source_document", "unknown"),
                chunk_index=meta.get("chunk_index", -1),
                score=round(similarity, 4),
                metadata=meta,
                page=meta.get("page"),
            )
        )

    return chunks