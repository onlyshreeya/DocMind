from typing import List, Optional

import google.generativeai as genai

from app.config import settings
from app.domains import Domain, get_profile
from app.retrieval import RetrievedChunk

genai.configure(api_key=settings.gemini_api_key)

# Tuning constants for the "was this a specific question?" heuristic below.
REFERENCE_SCORE_THRESHOLD = 0.72
REFERENCE_MARGIN_THRESHOLD = 0.08


def _build_context_block(chunks: List[RetrievedChunk]) -> str:
    parts = []
    for i, c in enumerate(chunks):
        parts.append(
            f"[Excerpt {i+1} | source: {c.source_document} | "
            f"chunk #{c.chunk_index} | relevance: {c.score}]\n{c.text}"
        )
    return "\n\n".join(parts)


def _history_to_gemini(chat_history):
    if not chat_history:
        return []
    converted = []
    for m in chat_history:
        role = "model" if m["role"] == "assistant" else "user"
        converted.append({"role": role, "parts": [m["content"]]})
    return converted


def _pick_reference(chunks: List[RetrievedChunk]) -> Optional[dict]:
    """
    Only surface a "jump to this page" link when the question looks
    genuinely specific — i.e. one chunk clearly stands out from the rest,
    rather than several chunks contributing more or less equally (which
    usually means a broad/summary question where no single page is "the"
    answer). Only PDFs have page numbers, so anything else returns None.
    """
    if not chunks:
        return None
    ranked = sorted(chunks, key=lambda c: -c.score)
    top = ranked[0]
    if top.page is None:
        return None
    if top.score < REFERENCE_SCORE_THRESHOLD:
        return None
    if len(ranked) > 1 and (top.score - ranked[1].score) < REFERENCE_MARGIN_THRESHOLD:
        return None
    return {"source_document": top.source_document, "page": top.page}


def generate_answer(query: str, chunks: List[RetrievedChunk], domain: Domain, chat_history=None) -> dict:
    profile = get_profile(domain)
    context_block = _build_context_block(chunks)

    system_prompt = (
        f"{profile.system_prompt}\n\n{profile.answer_guardrails}\n\n"
        "Answer only using the excerpts below. If they don't contain the answer, "
        "say so explicitly instead of guessing.\n\n"
        "Formatting: write in clear, natural prose or well-structured markdown "
        "(use **bold**, numbered lists, or bullet points where that genuinely "
        "aids readability -- don't force a list structure on a simple answer).\n\n"
        "Citations: the excerpts are internally numbered for your own reference "
        "only -- never expose labels like 'Excerpt 1' or 'chunk #' in your "
        "answer, since the reader has no way to look those up. If a specific "
        "claim needs attribution, refer to the source document by its filename "
        "instead, and only when it meaningfully helps (not after every "
        "sentence). Do not end your answer with a list of excerpts used."
    )

    user_content = f"Excerpts:\n\n{context_block}\n\nQuestion: {query}"

    model = genai.GenerativeModel(
        model_name=settings.gemini_model,
        system_instruction=system_prompt,
    )

    history = _history_to_gemini(chat_history)
    chat = model.start_chat(history=history)
    response = chat.send_message(user_content)

    return {
        "answer": response.text,
        "sources": [
            {
                "source_document": c.source_document,
                "chunk_index": c.chunk_index,
                "score": c.score,
                "excerpt": c.text[:300],
                "page": c.page,
            }
            for c in chunks
        ],
        "reference": _pick_reference(chunks),
    }