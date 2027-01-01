import logging
import re
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.analyzer import analyze_log
from app.ai_orchestrator import analyze_with_ai

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("project_k.api")

app = FastAPI(title="Project K API", description="AI-powered CI/CD Pipeline Failure Analyzer", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

BACKEND_DIR = Path(__file__).resolve().parents[1]
UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_EXTENSIONS = {".txt", ".log"}
MAX_FILE_SIZE = config.AI_MAX_LOG_SIZE_MB * 1024 * 1024

@app.get("/")
def home():
    return {"message": "Welcome to Project K", "status": "Backend is running"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}

@app.post("/api/logs/upload")
async def upload_log(file: UploadFile = File(...)):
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
    (UPLOAD_DIR / f"{failure_id}{extension}").write_text(log_text, encoding="utf-8")
    logger.info("Pipeline log uploaded failure_id=%s bytes=%d", failure_id, len(content))
    return {"message": "Log uploaded successfully", "failure_id": failure_id,
            "original_filename": Path(file.filename or "pipeline.log").name, "status": "uploaded"}

@app.post("/api/logs/{failure_id}/analyze")
def analyze_uploaded_log(failure_id: str):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", failure_id):
        raise HTTPException(status_code=400, detail="Invalid failure ID.")
    matches = [path for suffix in ALLOWED_EXTENSIONS if (path := UPLOAD_DIR / f"{failure_id}{suffix}").is_file()]
    if not matches:
        raise HTTPException(status_code=404, detail="Log file not found.")
    file_path = matches[0]
    try:
        log_text = file_path.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Unable to read uploaded log failure_id=%s", failure_id)
        raise HTTPException(status_code=500, detail="Unable to read the uploaded log.")
    logger.info("Analysis requested failure_id=%s", failure_id)
    rule_result = analyze_log(log_text)
    if rule_result.get("status") != "analysis_completed":
        raise HTTPException(status_code=400, detail=rule_result.get("message", "Analysis failed."))
    if rule_result.get("sufficient"):
        analysis = {key: value for key, value in rule_result.items() if key not in {"status", "sufficient"}}
        analysis.update({"failure_id": failure_id, "analysis_completed": True, "provider": None,
                         "model": None, "attempts": []})
        logger.info("Rule-based analysis completed failure_id=%s category=%s", failure_id, analysis["failure_category"])
    else:
        analysis = analyze_with_ai(failure_id, log_text, rule_result.get("matched_lines", []))
    return {"failure_id": failure_id, "filename": file_path.name, "analysis": analysis}
