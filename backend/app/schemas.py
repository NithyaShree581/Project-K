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
    attempts: list[Attempt] = Field(default_factory=list)
    matched_lines: list[str] = Field(default_factory=list)
