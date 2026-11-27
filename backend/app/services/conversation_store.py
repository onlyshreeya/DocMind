"""Small JSON-backed persistence for conversation mode and document scope."""
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[3]
STORAGE_DIR = PROJECT_DIR / "storage"
CONVERSATIONS_FILE = STORAGE_DIR / "conversations.json"
_lock = threading.RLock()


def _load() -> dict[str, dict]:
    try:
        value = json.loads(CONVERSATIONS_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def get_conversation(conversation_id: str) -> dict | None:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", conversation_id)
    with _lock:
        return _load().get(safe_id)


def save_conversation(conversation_id: str, mode: str, document_ids: list[str]) -> dict:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", conversation_id)
    if not safe_id:
        raise ValueError("Invalid conversation ID.")
    if mode not in {"Legal", "Academic", "General"}:
        raise ValueError("Mode must be Legal, Academic, or General.")
    now = datetime.now(timezone.utc).isoformat()
    with _lock:
        conversations = _load()
        previous = conversations.get(safe_id, {})
        record = {
            "conversation_id": safe_id,
            "mode": mode,
            "document_ids": list(dict.fromkeys(str(item) for item in document_ids if item)),
            "created_at": previous.get("created_at", now),
            "updated_at": now,
            "query_progress": previous.get("query_progress", []),
        }
        conversations[safe_id] = record
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        temporary = CONVERSATIONS_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(conversations, indent=2), encoding="utf-8")
        temporary.replace(CONVERSATIONS_FILE)
        return record


def update_query_progress(conversation_id: str, stage: str, status: str,
                          duration_seconds: float | None = None, error: str | None = None) -> dict:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", conversation_id)
    with _lock:
        conversations = _load()
        record = conversations.get(safe_id)
        if record is None:
            return {}
        stages = record.setdefault("query_progress", [])
        entry = next((item for item in stages if item.get("stage") == stage), None)
        if entry is None:
            entry = {"stage": stage}
            stages.append(entry)
        entry.update({"status": status, "updated_at": datetime.now(timezone.utc).isoformat()})
        if duration_seconds is not None:
            entry["duration_seconds"] = duration_seconds
        if error:
            entry["error"] = error
        record["updated_at"] = datetime.now(timezone.utc).isoformat()
        temporary = CONVERSATIONS_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(conversations, indent=2), encoding="utf-8")
        temporary.replace(CONVERSATIONS_FILE)
        return record


def reset_query_progress(conversation_id: str) -> None:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", conversation_id)
    with _lock:
        conversations = _load()
        record = conversations.get(safe_id)
        if record is None:
            return
        record["query_progress"] = []
        record["updated_at"] = datetime.now(timezone.utc).isoformat()
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        temporary = CONVERSATIONS_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(conversations, indent=2), encoding="utf-8")
        temporary.replace(CONVERSATIONS_FILE)


def remove_document_from_conversations(document_id: str) -> None:
    with _lock:
        conversations = _load()
        changed = False
        for record in conversations.values():
            current = record.get("document_ids", [])
            updated = [item for item in current if str(item) != str(document_id)]
            if updated != current:
                record["document_ids"] = updated
                record["updated_at"] = datetime.now(timezone.utc).isoformat()
                changed = True
        if changed:
            STORAGE_DIR.mkdir(parents=True, exist_ok=True)
            temporary = CONVERSATIONS_FILE.with_suffix(".tmp")
            temporary.write_text(json.dumps(conversations, indent=2), encoding="utf-8")
            temporary.replace(CONVERSATIONS_FILE)
