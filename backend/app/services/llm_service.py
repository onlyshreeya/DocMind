import os
from pathlib import Path

from dotenv import load_dotenv
from agno.models.ollama import Ollama

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

MODEL_ID = os.getenv("DOCMIND_LLM_MODEL", "llama3.2:3b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

MODEL_OPTIONS = {
    "num_ctx": 2048,
    "num_predict": 120,
    "temperature": 0.1,
}

_model = None

def get_local_llm() -> Ollama:
    global _model
    if _model is None:
        _model = Ollama(
            id=MODEL_ID,
            host=OLLAMA_HOST,
            api_key=None,
            options=MODEL_OPTIONS,
            keep_alive="30m",
        )
    return _model
