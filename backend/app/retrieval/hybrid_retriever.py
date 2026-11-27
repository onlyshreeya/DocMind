
import math
import re
from collections import Counter


STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were",
    "what", "which", "who", "whom", "when", "where",
    "why", "how", "do", "does", "did",
    "of", "for", "to", "in", "on", "at", "by",
    "with", "from", "about", "and", "or", "but",
    "during", "their", "they", "them", "this", "that",
    "these", "those", "it", "its", "be", "been",
    "being", "as", "into", "your", "you", "we",
    "our", "us", "me", "my",
}


def tokenize(text: str) -> list[str]:
    """Normalize text into searchable terms."""
    tokens = re.findall(
        r"[a-zA-Z0-9]+(?:[-_][a-zA-Z0-9]+)*",
        text.lower(),
    )

    return [
        token for token in tokens
        if token not in STOPWORDS
    ]


def bm25_scores(
    query: str,
    documents: list[str],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Calculate BM25 relevance scores for text chunks."""

    query_terms = list(dict.fromkeys(tokenize(query)))
    tokenized_docs = [tokenize(doc) for doc in documents]

    if not query_terms or not tokenized_docs:
        return [0.0] * len(documents)

    doc_lengths = [len(doc) for doc in tokenized_docs]
    avg_doc_length = sum(doc_lengths) / max(len(doc_lengths), 1)

    document_frequency = Counter()

    for tokens in tokenized_docs:
        document_frequency.update(set(tokens))

    total_docs = len(tokenized_docs)
    scores = []

    for tokens, doc_length in zip(tokenized_docs, doc_lengths):
        term_frequency = Counter(tokens)
        score = 0.0

        for term in query_terms:
            frequency = term_frequency.get(term, 0)

            if frequency == 0:
                continue

            df = document_frequency.get(term, 0)

            idf = math.log(
                1 + (total_docs - df + 0.5) / (df + 0.5)
            )

            denominator = frequency + k1 * (
                1 - b + b * doc_length / max(avg_doc_length, 1)
            )

            score += idf * (
                frequency * (k1 + 1)
            ) / denominator

        scores.append(score)

    return scores


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    constant: int = 60,
) -> dict[str, float]:
    """Combine independent rankings using Reciprocal Rank Fusion."""

    fused_scores = {}

    for ranked_list in ranked_lists:
        for rank, item_id in enumerate(ranked_list, start=1):
            fused_scores[item_id] = (
                fused_scores.get(item_id, 0.0)
                + 1.0 / (constant + rank)
            )

    return fused_scores
