from functools import lru_cache
from typing import List, Dict, Any

import chromadb

from app.config import settings


@lru_cache(maxsize=1)
def get_client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=settings.chroma_persist_dir)


def get_collection(collection_id: str):
    """
    One Chroma collection per 'folder' (a user's set of uploaded documents).
    collection_id should be something like f"{user_id}_{folder_id}".
    """
    client = get_client()
    return client.get_or_create_collection(name=collection_id)


def upsert_chunks(
    collection_id: str,
    ids: List[str],
    embeddings: List[List[float]],
    documents: List[str],
    metadatas: List[Dict[str, Any]],
):
    collection = get_collection(collection_id)
    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas,
    )


def query_collection(
    collection_id: str,
    query_embedding: List[float],
    n_results: int = 10,
    where: Dict[str, Any] | None = None,
):
    collection = get_collection(collection_id)
    return collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
        where=where,
    )
