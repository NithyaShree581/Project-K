# Project K backend

## Architecture

FastAPI accepts `.txt` and `.log` uploads, assigns a UUID, and saves the log under `backend/uploads/`. The analyze endpoint runs the conservative Python rules first. Known failures return immediately. Ambiguous logs go to `app.ai_orchestrator`, which sends only a redacted and bounded excerpt to Gemini Flash, Gemini Flash-Lite, then Groq GPT-OSS 20B. Provider adapters live in `app/providers`; Pydantic validates the common response schema.

AI analysis is returned in the existing `{ failure_id, filename, analysis }` API envelope. The dashboard receives the same response immediately. Responses are not written to disk. A short in-memory cache coalesces duplicate requests by failure ID; it is process-local and disappears on restart. Multiple workers do not share cache or circuit state, and an upstream call that completed while its response was lost cannot be guaranteed exactly once.

GitHub Actions posts selected command output to `POST /api/github/workflow-failure` with a bearer token configured as `PROJECT_K_INGEST_TOKEN`. The endpoint validates metadata and size, then calls the same `_analyze_text` routine as manual upload. It deduplicates by repository, workflow run ID, run attempt, and job. The latest 50 summaries are held temporarily in process memory for `GITHUB_SESSION_TTL` seconds so the dashboard can poll `GET /api/github/workflow-failures`; raw GitHub logs are not stored in this index. The read endpoint is intended for the existing trusted/private backend deployment, which has no user login system yet.

## Setup and run

From the repository root in PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

The existing `backend/.env` is ignored by Git. Edit that file locally and enter your own keys in `GEMINI_API_KEY` and `GROQ_API_KEY`. Empty values are safe: the rule analyzer and manual upload continue working without AI. Never put provider keys in the frontend.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | empty | Gemini credential |
| `GEMINI_PRIMARY_MODEL` | `gemini-3.8-flash` | Primary Gemini model |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash-lite` | Gemini fallback |
| `GROQ_API_KEY` | empty | Groq credential |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq fallback model |
| `AI_MAX_RETRIES` | `2` | Extra retries per configured model for temporary failures |
| `AI_RETRY_BASE_DELAY` | `1` | Retry delay multiplier in seconds (1s, then 2s) |
| `AI_REQUEST_TIMEOUT` | `30` | Per-request provider timeout in seconds |
| `AI_MAX_LOG_SIZE_MB` | `5` | Upload limit and maximum AI excerpt size |
| `AI_MAX_OUTPUT_TOKENS` | `700` | Provider output cap |
| `AI_ENABLE_GEMINI` | `true` | Enable both Gemini models |
| `AI_ENABLE_GROQ` | `true` | Enable Groq fallback |
| `AI_PROVIDER_COOLDOWN` | `60` | Circuit-breaker cooldown after temporary failure |
| `AI_DEDUPE_TTL` | `300` | Completed in-memory response reuse window |
| `PROJECT_K_INGEST_TOKEN` | empty | Bearer token required by GitHub Actions ingestion |
| `GITHUB_SESSION_TTL` | `3600` | Lifetime in seconds for temporary dashboard workflow summaries |

Model IDs are configurable because provider catalogs and access change. The defaults were checked against the current [Gemini model catalog](https://ai.google.dev/gemini-api/docs/models), [Gemini deprecation guide](https://ai.google.dev/gemini-api/docs/deprecations), and [Groq supported models](https://console.groq.com/docs/models): Gemini `gemini-3.8-flash`, Gemini `gemini-3.5-flash-lite`, and Groq `openai/gpt-oss-20b`. Provider account access and quotas can still vary. No pricing or quota is hardcoded.

## Retry and failover behavior

Temporary network/timeouts and HTTP 408, 429, 500, 502, 503, and 504 can be retried per configured model, bounded by `AI_MAX_RETRIES`; exponential delays use the configured base. A numeric `Retry-After` is honored up to three seconds. Provider/model then moves through cooldown. Permanent errors are not retried and move directly to the next configured model. Gemini Flash-Lite and Groq are attempted after earlier choices fail. A malformed or incomplete JSON result gets one correction request on that same model before fallback. Provider SDK retries are disabled so orchestration owns the retry policy.

Health counters and cooldowns live in process memory. Logs omit prompt text, credentials, and exception messages; provider, model, status class, latency, and token use when reported are logged. Secret redaction is best-effort and cannot recognize every proprietary credential format, so CI logs should still be treated as sensitive.

## Tests

```powershell
python -m pytest
```

Tests mock provider calls and do not need API keys or paid credits.
