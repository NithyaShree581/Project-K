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
AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-2").strip()
AWS_S3_BUCKET = os.getenv("AWS_S3_BUCKET", "").strip()
AWS_STORAGE_ENABLED = _bool("AWS_STORAGE_ENABLED", False)
AWS_CLOUDWATCH_ENABLED = _bool("AWS_CLOUDWATCH_ENABLED", False)
AWS_CLOUDWATCH_NAMESPACE = os.getenv("AWS_CLOUDWATCH_NAMESPACE", "Project-K/Application").strip()
AWS_CLOUDWATCH_LOG_GROUP = os.getenv("AWS_CLOUDWATCH_LOG_GROUP", "/project-k/application").strip()
AWS_SNS_ENABLED = _bool("AWS_SNS_ENABLED", False)
AWS_SNS_TOPIC_ARN = os.getenv("AWS_SNS_TOPIC_ARN", "").strip()
AWS_PARAMETER_STORE_ENABLED = _bool("AWS_PARAMETER_STORE_ENABLED", False)
AWS_PARAMETER_STORE_PREFIX = os.getenv("AWS_PARAMETER_STORE_PREFIX", "/project-k/production").strip().rstrip("/")
AWS_S3_SSE = os.getenv("AWS_S3_SSE", "AES256").strip()
PROJECT_K_PUBLIC_URL = os.getenv("PROJECT_K_PUBLIC_URL", "").strip().rstrip("/")
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
CORS_ALLOWED_ORIGINS = [origin.strip() for origin in os.getenv(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",") if origin.strip()]

def validate_production_config() -> list[str]:
    """Return safe, non-secret configuration errors before production startup."""
    errors: list[str] = []
    if not CORS_ALLOWED_ORIGINS or any("localhost" in origin or "127.0.0.1" in origin or origin == "*" for origin in CORS_ALLOWED_ORIGINS):
        errors.append("CORS_ALLOWED_ORIGINS must contain only the deployed dashboard origin(s).")
    if PROJECT_K_PUBLIC_URL and not PROJECT_K_PUBLIC_URL.startswith("https://"):
        errors.append("PROJECT_K_PUBLIC_URL must use HTTPS in production.")
    if AWS_STORAGE_ENABLED and not AWS_S3_BUCKET:
        errors.append("AWS_S3_BUCKET is required when AWS_STORAGE_ENABLED=true.")
    if (AWS_STORAGE_ENABLED or AWS_CLOUDWATCH_ENABLED or AWS_SNS_ENABLED or AWS_PARAMETER_STORE_ENABLED) and not AWS_REGION:
        errors.append("AWS_REGION is required when an AWS integration is enabled.")
    if AWS_SNS_ENABLED and not AWS_SNS_TOPIC_ARN:
        errors.append("AWS_SNS_TOPIC_ARN is required when AWS_SNS_ENABLED=true.")
    if AWS_PARAMETER_STORE_ENABLED and not AWS_PARAMETER_STORE_PREFIX.startswith("/"):
        errors.append("AWS_PARAMETER_STORE_PREFIX must be an absolute Parameter Store path.")
    return errors

if AWS_PARAMETER_STORE_ENABLED:
    from app.parameter_store import load_secret_overrides
    _ssm_values = load_secret_overrides(AWS_REGION, AWS_PARAMETER_STORE_PREFIX)
    GEMINI_API_KEY = GEMINI_API_KEY or _ssm_values.get("GEMINI_API_KEY", "")
    GEMINI_API_KEY = GEMINI_API_KEY.strip()
    GROQ_API_KEY = GROQ_API_KEY or _ssm_values.get("GROQ_API_KEY", "")
    GROQ_API_KEY = GROQ_API_KEY.strip()
    PROJECT_K_INGEST_TOKEN = PROJECT_K_INGEST_TOKEN or _ssm_values.get("PROJECT_K_INGEST_TOKEN", "")
    PROJECT_K_INGEST_TOKEN = PROJECT_K_INGEST_TOKEN.strip()
