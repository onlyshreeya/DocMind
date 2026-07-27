import uuid
from fastapi import APIRouter, UploadFile, File, Form, HTTPException

from app.domains import Domain, get_profile
from app.parsing import extract_text
from app.chunking import adaptive_chunk
from app.embeddings import embed_texts
from app.vectorstore import upsert_chunks

router = APIRouter(prefix="/ingest", tags=["ingest"])


def build_preview(text: str, max_chars: int = 600) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_chars:
        return collapsed
    cut = collapsed[:max_chars]
    last_space = cut.rfind(" ")
    return (cut[:last_space] if last_space > 0 else cut).rstrip() + "…"


@router.post("/upload")
async def upload_document(
    collection_id: str = Form(...),
    domain: Domain = Form(...),
    file: UploadFile = File(...),
):
    try:
        file_bytes = await file.read()
        extracted = extract_text(file.filename, file_bytes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not extracted.text.strip():
        raise HTTPException(status_code=422, detail="No extractable text found in file.")

    profile = get_profile(domain)
    chunks = adaptive_chunk(extracted.text, profile, page_offsets=extracted.page_offsets)

    if not chunks:
        raise HTTPException(status_code=422, detail="Chunking produced no segments.")

    texts = [c.text for c in chunks]
    embeddings = embed_texts(texts)
    ids = [f"{file.filename}_{c.index}_{uuid.uuid4().hex[:8]}" for c in chunks]
    metadatas = [
        {
            "source_document": file.filename,
            "chunk_index": c.index,
            "char_start": c.char_start,
            "char_end": c.char_end,
            "domain": domain.value,
            **({"page": c.page} if c.page is not None else {}),
        }
        for c in chunks
    ]

    upsert_chunks(collection_id, ids, embeddings, texts, metadatas)

    return {
        "filename": file.filename,
        "domain": domain.value,
        "chunks_created": len(chunks),
        "collection_id": collection_id,
        "preview": build_preview(extracted.text),
    }