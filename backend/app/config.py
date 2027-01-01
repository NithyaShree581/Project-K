"""Environment-backed application settings."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}

def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default

def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_PRIMARY_MODEL = os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.8-flash").strip()
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
AI_MAX_RETRIES = max(0, min(_int("AI_MAX_RETRIES", 2), 5))
AI_RETRY_BASE_DELAY = max(0.0, min(_float("AI_RETRY_BASE_DELAY", 1), 10))
AI_REQUEST_TIMEOUT = max(1.0, min(_float("AI_REQUEST_TIMEOUT", 30), 120))
AI_MAX_LOG_SIZE_MB = max(1, min(_int("AI_MAX_LOG_SIZE_MB", 5), 20))
AI_MAX_OUTPUT_TOKENS = max(128, min(_int("AI_MAX_OUTPUT_TOKENS", 700), 8192))
AI_ENABLE_GEMINI = _bool("AI_ENABLE_GEMINI", True)
AI_ENABLE_GROQ = _bool("AI_ENABLE_GROQ", True)
AI_PROVIDER_COOLDOWN = max(5.0, min(_float("AI_PROVIDER_COOLDOWN", 60), 3600))
AI_DEDUPE_TTL = max(1.0, min(_float("AI_DEDUPE_TTL", 300), 3600))
PROJECT_K_INGEST_TOKEN = os.getenv("PROJECT_K_INGEST_TOKEN", "").strip()
GITHUB_SESSION_TTL = max(60, min(_int("GITHUB_SESSION_TTL", 3600), 86400))
