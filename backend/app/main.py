import logging
import json
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, UploadFile, File, HTTPException, Header
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import config
from app.analyzer import analyze_log
from app.ai_orchestrator import analyze_with_ai, provider_health
from app.redaction import redact_secrets
from app.schemas import GitHubWorkflowFailure
from app.storage import LogStorageError, get_log_storage
from app.observability import record_analysis, record_request_error

class SafeJsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                           "level": record.levelname, "logger": record.name,
                           "message": record.getMessage()}, ensure_ascii=False)

_handler = logging.StreamHandler()
_handler.setFormatter(SafeJsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[_handler], force=True)
logger = logging.getLogger("project_k.api")

app = FastAPI(title="Project K API", description="AI-powered CI/CD Pipeline Failure Analyzer", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ALLOWED_ORIGINS,
                   allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
if config.APP_ENV == "production":
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.APP_ALLOWED_HOSTS)

if config.APP_ENV == "production":
    _configuration_errors = config.validate_production_config()
    if _configuration_errors:
        raise RuntimeError("Invalid production configuration: " + " ".join(_configuration_errors))

@app.middleware("http")
async def reject_oversized_github_request(request, call_next):
    if request.url.path == "/api/github/workflow-failure":
        try:
            declared_size = int(request.headers.get("content-length", "0"))
        except ValueError:
            declared_size = 0
        if declared_size > MAX_FILE_SIZE + 64 * 1024:
            return JSONResponse(status_code=413, content={"detail": "Workflow request exceeds the configured log size limit."})
    return await call_next(request)

BACKEND_DIR = Path(__file__).resolve().parents[1]
UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_EXTENSIONS = {".txt", ".log"}
MAX_FILE_SIZE = config.AI_MAX_LOG_SIZE_MB * 1024 * 1024
USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_github_lock = threading.RLock()
_github_results: dict[str, tuple[float, dict]] = {}
_github_inflight: dict[str, threading.Event] = {}

@app.get("/")
def home():
    return {"message": "Welcome to Project K", "status": "Backend is running"}

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "max_upload_size_mb": config.AI_MAX_LOG_SIZE_MB,
        "ai_providers": [
            {"provider": "gemini", "enabled": config.AI_ENABLE_GEMINI,
             "configured": bool(config.GEMINI_API_KEY),
             "models": [config.GEMINI_PRIMARY_MODEL, config.GEMINI_FALLBACK_MODEL]},
            {"provider": "groq", "enabled": config.AI_ENABLE_GROQ,
             "configured": bool(config.GROQ_API_KEY), "models": [config.GROQ_MODEL]},
        ],
        "provider_health": provider_health(),
    }

def authenticated_user_id(authorization: str | None) -> str:
    if not config.PROJECT_K_USER_TOKENS:
        raise HTTPException(status_code=503, detail="User authentication is not configured on this backend.")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="A valid user bearer token is required.")
    supplied_token = authorization.removeprefix("Bearer ").strip()
    authenticated_user = None
    for user_id, expected_token in config.PROJECT_K_USER_TOKENS.items():
        if secrets.compare_digest(supplied_token, expected_token):
            authenticated_user = user_id
    if authenticated_user is None:
        raise HTTPException(status_code=401, detail="A valid user bearer token is required.")
    return authenticated_user

@app.get("/api/auth/session")
def auth_session(authorization: str | None = Header(default=None)):
    return {"user_id": authenticated_user_id(authorization)}

def _analyze_text(failure_id: str, log_text: str, source: str = "manual") -> dict:
    # Rules, returned matched lines, and any AI call receive the same scrubbed log.
    started = time.perf_counter()
    safe_log = redact_secrets(log_text)
    rule_result = analyze_log(safe_log)
    if rule_result.get("status") != "analysis_completed":
        record_request_error()
        raise HTTPException(status_code=400, detail=rule_result.get("message", "Analysis failed."))
    if rule_result.get("sufficient"):
        analysis = {key: value for key, value in rule_result.items() if key not in {"status", "sufficient"}}
        analysis.update({"failure_id": failure_id, "analysis_completed": True, "provider": None,
                         "model": None, "attempts": []})
        logger.info("Rule-based analysis completed failure_id=%s category=%s", failure_id, analysis["failure_category"])
    else:
        analysis = analyze_with_ai(failure_id, safe_log, rule_result.get("matched_lines", []))
    record_analysis(analysis, round((time.perf_counter() - started) * 1000), source)
    return analysis

@app.post("/api/logs/upload")
async def upload_log(file: UploadFile = File(...), authorization: str | None = Header(default=None)):
    user_id = authenticated_user_id(authorization)
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only .txt and .log files are allowed.")
    content = await file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail=f"File size cannot exceed {config.AI_MAX_LOG_SIZE_MB} MB.")
    try:
        log_text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="The log file must contain valid UTF-8 text.")
    failure_id = str(uuid4())
    try:
        stored_name = get_log_storage(UPLOAD_DIR).save_log(failure_id, log_text, extension, user_id=user_id)
    except LogStorageError:
        record_request_error()
        raise HTTPException(status_code=503, detail="The log could not be stored. Please retry shortly.") from None
    logger.info("Pipeline log uploaded failure_id=%s bytes=%d", failure_id, len(content))
    return {"message": "Log uploaded successfully", "failure_id": failure_id,
            "original_filename": Path(file.filename or "pipeline.log").name, "status": "uploaded",
            "storage": "s3" if stored_name.startswith("raw-logs/") else "local"}

@app.post("/api/logs/{failure_id}/analyze")
def analyze_uploaded_log(failure_id: str, authorization: str | None = Header(default=None)):
    user_id = authenticated_user_id(authorization)
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", failure_id):
        raise HTTPException(status_code=400, detail="Invalid failure ID.")
    try:
        log_text = get_log_storage(UPLOAD_DIR).get_log(failure_id, user_id=user_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Log file not found.") from None
    except LogStorageError:
        record_request_error()
        raise HTTPException(status_code=503, detail="The stored log is temporarily unavailable.") from None
    logger.info("Analysis requested failure_id=%s", failure_id)
    analysis = _analyze_text(failure_id, log_text, source="manual")
    return {"failure_id": failure_id, "filename": f"{failure_id}.log", "analysis": analysis}

def _prune_github_results(now: float) -> None:
    for key, (expires_at, _) in list(_github_results.items()):
        if expires_at <= now:
            _github_results.pop(key, None)

@app.post("/api/github/workflow-failure")
def ingest_github_failure(payload: GitHubWorkflowFailure, authorization: str | None = Header(default=None)):
    configured_token = config.PROJECT_K_INGEST_TOKEN
    if not configured_token:
        raise HTTPException(status_code=503, detail="GitHub ingestion is not configured on this backend.")
    supplied_token = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not authorization or not authorization.startswith("Bearer ") or not secrets.compare_digest(supplied_token, configured_token):
        raise HTTPException(status_code=401, detail="Invalid GitHub ingestion credentials.")

    log_bytes = payload.log_text.encode("utf-8")
    if not log_bytes.strip():
        raise HTTPException(status_code=400, detail="Workflow log content cannot be empty.")
    if len(log_bytes) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail=f"Workflow log cannot exceed {config.AI_MAX_LOG_SIZE_MB} MB.")

    owner, repository_name = payload.repository.split("/", 1)
    run_key = ":".join((payload.repository.lower(), payload.workflow_run_id,
                        str(payload.run_attempt), payload.job_name.lower()))
    now = time.monotonic()
    with _github_lock:
        _prune_github_results(now)
        cached = _github_results.get(run_key)
        event = _github_inflight.get(run_key)
        is_owner = event is None
        if is_owner:
            event = threading.Event()
            _github_inflight[run_key] = event
    if not is_owner:
        event.wait(config.AI_REQUEST_TIMEOUT * 3 + 5)
        with _github_lock:
            cached = _github_results.get(run_key)
            if cached:
                return {**cached[1], "duplicate": True}
        raise HTTPException(status_code=503, detail="A matching workflow analysis is still processing. Retry shortly.")
    if cached:
        with _github_lock:
            _github_inflight.pop(run_key, None)
            event.set()
        return {**cached[1], "duplicate": True}

    failure_id = str(uuid4())
    workflow_url = f"https://github.com/{owner}/{repository_name}/actions/runs/{payload.workflow_run_id}"
    metadata = {
        "repository": payload.repository,
        "workflow_name": payload.workflow_name,
        "workflow_run_id": payload.workflow_run_id,
        "run_number": payload.run_number,
        "run_attempt": payload.run_attempt,
        "branch": payload.branch,
        "commit_sha": payload.commit_sha,
        "commit_message": redact_secrets(payload.commit_message),
        "job_name": payload.job_name,
        "workflow_url": workflow_url,
        "workflow_status": payload.workflow_status,
        "event_type": payload.event_type,
        "timestamp": payload.timestamp.isoformat(),
    }
    try:
        logger.info("GitHub Actions failure received failure_id=%s repository=%s run_id=%s", failure_id, payload.repository, payload.workflow_run_id)
        try:
            stored_name = get_log_storage(UPLOAD_DIR).save_log(failure_id, payload.log_text, ".log")
        except LogStorageError:
            record_request_error()
            raise HTTPException(status_code=503, detail="The workflow log could not be stored. Retry shortly.") from None
        analysis = _analyze_text(failure_id, payload.log_text, "github_actions")
        result = {"failure_id": failure_id, "source": "github_actions", "metadata": metadata,
                  "analysis": analysis, "duplicate": False,
                  "raw_log_storage": "s3" if stored_name.startswith("raw-logs/") else "local"}
        with _github_lock:
            _prune_github_results(time.monotonic())
            _github_results[run_key] = (time.monotonic() + config.GITHUB_SESSION_TTL, result)
            while len(_github_results) > 50:
                _github_results.pop(next(iter(_github_results)))
        return result
    finally:
        with _github_lock:
            _github_inflight.pop(run_key, None)
            event.set()
