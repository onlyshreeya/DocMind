import json
import re
from pathlib import Path
from datetime import datetime, timezone

PROJECT_DIR = Path(__file__).resolve().parents[3]
MEMORY_DIR = PROJECT_DIR / "storage" / "conversation_memory"

MEMORY_DIR.mkdir(parents=True, exist_ok=True)


def extract_entities(text: str) -> list[str]:
    """Extract likely named entities while filtering common sentence words."""

    stop_words = {
        "tell", "what", "when", "where", "why", "who",
        "how", "which", "the", "this", "that", "these",
        "those", "and", "but", "about", "with", "from",
        "your", "their", "they", "there", "its", "it",
        "me", "you", "i", "we", "he", "she",
    }

    patterns = [
        r"\b[A-Z][a-zA-Z0-9]*(?:\s+[A-Z][a-zA-Z0-9]*){0,3}\b",
        r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:INR|Rs\.?|months?|years?)\b",
    ]

    entities = set()

    for pattern in patterns:
        for match in re.findall(pattern, text):
            cleaned = match.strip()
            words = cleaned.casefold().split()

            if not cleaned or all(word in stop_words for word in words):
                continue

            if words[0] in stop_words:
                continue

            if len(cleaned) > 1:
                entities.add(cleaned)

    return sorted(entities)

def memory_path(conversation_id: str) -> Path:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", conversation_id)

    if not safe_id:
        raise ValueError("Invalid conversation ID.")

    return MEMORY_DIR / f"{safe_id}.json"


def load_memory(conversation_id: str) -> dict:
    path = memory_path(conversation_id)

    if not path.exists():
        return {
            "conversation_id": conversation_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "turns": [],
            "entities": {},
        }

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def save_memory(memory: dict) -> None:
    path = memory_path(memory["conversation_id"])
    temporary_path = path.with_suffix(".tmp")

    with open(temporary_path, "w", encoding="utf-8") as file:
        json.dump(memory, file, indent=2, ensure_ascii=False)

    temporary_path.replace(path)


def update_memory(
    conversation_id: str,
    user_message: str,
    assistant_response: str,
) -> dict:

    if not user_message.strip():
        raise ValueError("User message cannot be empty.")

    memory = load_memory(conversation_id)

    turn_number = len(memory["turns"]) + 1
    timestamp = datetime.now(timezone.utc).isoformat()

    memory["turns"].append({
        "turn": turn_number,
        "user_message": user_message,
        "assistant_response": assistant_response,
        "timestamp": timestamp,
    })

    # Keep the most recent 20 conversation turns.
    memory["turns"] = memory["turns"][-20:]

    # Update entity salience.
    for entity in extract_entities(user_message):
        key = entity.casefold()

        existing = memory["entities"].get(key, {
            "name": entity,
            "mentions": 0,
            "salience": 0.0,
            "last_seen_turn": 0,
        })

        existing["mentions"] += 1
        existing["salience"] = min(
            1.0,
            existing["salience"] * 0.8 + 0.3
        )
        existing["last_seen_turn"] = turn_number

        memory["entities"][key] = existing

    # Apply gradual salience decay to older entities.
    for key, entity in memory["entities"].items():
        if entity["last_seen_turn"] != turn_number:
            entity["salience"] *= 0.95

    memory["updated_at"] = timestamp

    save_memory(memory)

    return memory


def rewrite_followup_query(
    conversation_id: str,
    current_query: str,
) -> dict:

    if not current_query.strip():
        raise ValueError("Query cannot be empty.")

    memory = load_memory(conversation_id)
    turns = memory.get("turns", [])

    followup_patterns = [
        r"\bit\b",
        r"\bthey\b",
        r"\bthem\b",
        r"\btheir\b",
        r"\bthat\b",
        r"\bthose\b",
        r"\bthis\b",
        r"\bwhat about\b",
        r"\band\b",
        r"\balso\b",
        r"\bhow much\b",
        r"\bhow long\b",
    ]

    is_followup = any(
        re.search(pattern, current_query, re.IGNORECASE)
        for pattern in followup_patterns
    )

    if not turns or not is_followup:
        return {
            "original_query": current_query,
            "rewritten_query": current_query,
            "is_followup": False,
            "context_used": [],
        }

    recent_turns = turns[-3:]

    # Keep the retrieval query short and content-bearing. The former prompt-like
    # rewrite copied several full turns plus instructions into BM25 and CBA,
    # diluting the actual follow-up question.
    previous_question = recent_turns[-1].get("user_message", "")

    recent_entities = sorted(
        [
            entity
            for entity in memory.get("entities", {}).values()
            if entity["salience"] >= 0.1
        ],
        key=lambda item: (
            item["salience"],
            item["mentions"],
            item["last_seen_turn"],
        ),
        reverse=True,
    )[:5]

    entity_names = [
        entity["name"]
        for entity in recent_entities
    ]

    rewritten_query = " ".join(
        part for part in (previous_question, current_query, " ".join(entity_names))
        if part
    )

    return {
        "original_query": current_query,
        "rewritten_query": rewritten_query,
        "is_followup": True,
        "context_used": entity_names,
    }


def get_conversation_memory(conversation_id: str) -> dict:
    memory = load_memory(conversation_id)

    return {
        "conversation_id": conversation_id,
        "turn_count": len(memory.get("turns", [])),
        "recent_turns": memory.get("turns", [])[-5:],
        "entities": sorted(
            memory.get("entities", {}).values(),
            key=lambda item: item["salience"],
            reverse=True,
        ),
    }
