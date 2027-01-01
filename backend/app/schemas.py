from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Attempt(BaseModel):
    provider: str
    model: str
    outcome: str
    error_type: str | None = None
    latency_ms: int | None = None

class AnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    failure_id: str
    analysis_completed: bool
    failure_category: str
    detected_error: str
    likely_root_cause: str
    suggested_solution: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    analysis_source: str
    provider: str | None = None
    model: str | None = None
    token_usage: int | None = Field(default=None, ge=0)
    attempts: list[Attempt] = Field(default_factory=list)
    matched_lines: list[str] = Field(default_factory=list)

class GitHubWorkflowFailure(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    log_text: str = Field(min_length=1)
    repository: str = Field(pattern=r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
    workflow_name: str = Field(min_length=1, max_length=200)
    workflow_run_id: str = Field(pattern=r"^\d{1,24}$")
    run_number: int = Field(ge=1)
    run_attempt: int = Field(default=1, ge=1)
    branch: str = Field(min_length=1, max_length=255)
    commit_sha: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    commit_message: str = Field(default="", max_length=4000)
    job_name: str = Field(min_length=1, max_length=200)
    workflow_status: Literal["failure"]
    event_type: str = Field(min_length=1, max_length=100)
    timestamp: datetime
