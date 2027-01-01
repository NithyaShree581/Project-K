
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from uuid import uuid4

from app.analyzer import analyze_log


app = FastAPI(
    title="Project K API",
    description="AI-powered CI/CD Pipeline Failure Analyzer",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {".txt", ".log"}
MAX_FILE_SIZE = 5 * 1024 * 1024


@app.get("/")
def home():
    return {
        "message": "Welcome to Project K",
        "status": "Backend is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/api/logs/upload")
async def upload_log(file: UploadFile = File(...)):

    extension = Path(file.filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only .txt and .log files are allowed."
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size cannot exceed 5 MB."
        )

    try:
        log_text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="The log file must contain valid UTF-8 text."
        )

    failure_id = str(uuid4())
    saved_filename = f"{failure_id}{extension}"

    file_path = UPLOAD_DIR / saved_filename
    file_path.write_text(log_text, encoding="utf-8")

    return {
        "message": "Log uploaded successfully",
        "failure_id": failure_id,
        "original_filename": file.filename,
        "status": "uploaded"
    }


@app.post("/api/logs/{failure_id}/analyze")
def analyze_uploaded_log(failure_id: str):

    matching_files = list(
        UPLOAD_DIR.glob(f"{failure_id}.*")
    )

    if not matching_files:
        raise HTTPException(
            status_code=404,
            detail="Log file not found."
        )

    file_path = matching_files[0]
    log_text = file_path.read_text(encoding="utf-8")

    analysis_result = analyze_log(log_text)

    return {
        "failure_id": failure_id,
        "filename": file_path.name,
        "analysis": analysis_result
    }
