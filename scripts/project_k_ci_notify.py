"""Submit a bounded, redacted CI excerpt and summarize the returned analysis."""

from __future__ import annotations

import html
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_LOG_BYTES = 3_500_000
MAX_ATTEMPTS = 3
RETRYABLE_STATUSES = {408, 429, 500, 502, 503, 504}

_SECRET_PATTERNS = (
    (re.compile(r"(?i)\b(authorization\s*[:=]\s*(?:bearer|basic)\s+)[^\s,;]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|passwd|secret)\b(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"), r"\1\2[REDACTED]"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16}|AIza[0-9A-Za-z_-]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,})\b"), "[REDACTED_CREDENTIAL]"),
    (re.compile(r"(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
)


class SubmissionError(Exception):
    """Safe category only; never carries a response body or request headers."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def should_submit(job_status: str) -> bool:
    return str(job_status).lower() == "failure"


def redact_log(text: str) -> str:
    safe = text
    for pattern, replacement in _SECRET_PATTERNS:
        safe = pattern.sub(replacement, safe)
    return safe


def bounded_log(text: str, limit: int = MAX_LOG_BYTES) -> str:
    safe = redact_log(text)
    encoded = safe.encode("utf-8", errors="replace")
    if len(encoded) <= limit:
        return safe
    marker = "...[earlier output omitted; final failure excerpt follows]...\n"
    suffix_budget = max(0, limit - len(marker.encode("utf-8")))
    return marker + encoded[-suffix_budget:].decode("utf-8", errors="ignore")


def build_payload(log_text: str, env: dict[str, str], now: datetime | None = None) -> dict | None:
    excerpt = bounded_log(log_text)
    if not excerpt.strip():
        return None
    try:
        run_number = int(env["RUN_NUMBER"])
        run_attempt = int(env["RUN_ATTEMPT"])
    except (KeyError, ValueError):
        raise SubmissionError("invalid_workflow_metadata") from None
    timestamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    return {
        "log_text": excerpt,
        "repository": env.get("REPOSITORY", ""),
        "workflow_name": env.get("WORKFLOW_NAME", ""),
        "workflow_run_id": env.get("WORKFLOW_RUN_ID", ""),
        "run_number": run_number,
        "run_attempt": run_attempt,
        "branch": env.get("BRANCH_NAME", ""),
        "commit_sha": env.get("COMMIT_SHA", ""),
        "job_name": env.get("JOB_NAME", ""),
        "workflow_status": "failure",
        "event_type": env.get("EVENT_TYPE", ""),
        "timestamp": timestamp,
    }


def validate_api_url(value: str) -> str:
    parsed = urlparse(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment):
        raise SubmissionError("invalid_backend_url")
    return value.rstrip("/")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _open_https(request: Request, timeout: int):
    return build_opener(_NoRedirect()).open(request, timeout=timeout)


def submit_payload(
    base_url: str,
    token: str,
    payload: dict,
    opener: Callable = _open_https,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    base = validate_api_url(base_url)
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    request = Request(
        f"{base}/api/github/workflow-failure",
        data=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(MAX_ATTEMPTS):
        try:
            with opener(request, 105) as response:
                if not 200 <= response.status < 300:
                    raise SubmissionError("backend_rejected_request")
                try:
                    result = json.loads(response.read())
                except (ValueError, UnicodeDecodeError):
                    raise SubmissionError("invalid_backend_response") from None
                if not isinstance(result, dict) or not isinstance(result.get("analysis"), dict):
                    raise SubmissionError("invalid_backend_response")
                return result
        except HTTPError as error:
            if error.code in {401, 403}:
                raise SubmissionError("authentication") from None
            if error.code not in RETRYABLE_STATUSES:
                raise SubmissionError("backend_rejected_request") from None
            if attempt + 1 == MAX_ATTEMPTS:
                break
        except (URLError, TimeoutError, OSError):
            if attempt + 1 == MAX_ATTEMPTS:
                break
        except SubmissionError:
            raise
        sleep(0.5 * (2**attempt))
    raise SubmissionError("backend_unavailable")


def _summary_text(value: object, limit: int = 1200) -> str:
    text = " ".join(str(value).split())[:limit]
    return html.escape(text, quote=False).replace("|", "\\|").replace("`", "\\`")


def format_summary(result: dict) -> str:
    analysis = result.get("analysis") or {}
    metadata = result.get("metadata") or {}
    lines = ["## Project K automatic failure analysis", ""]
    repository = metadata.get("repository")
    workflow = metadata.get("workflow_name")
    job = metadata.get("job_name")
    if repository or workflow or job:
        context = " · ".join(_summary_text(item) for item in (repository, workflow, job) if item)
        lines.extend([f"**Workflow:** {context}", ""])
    if result.get("duplicate") is True:
        lines.extend(["This workflow event was already analyzed; the backend returned its cached result.", ""])
    if analysis.get("analysis_completed") is False:
        lines.extend(["Analysis completed with limited provider results.", ""])
    for label, key in (("Failure category", "failure_category"), ("Likely root cause", "likely_root_cause")):
        value = analysis.get(key)
        if value is not None and str(value).strip():
            lines.extend([f"**{label}:** {_summary_text(value)}", ""])
    evidence = analysis.get("matched_lines")
    if isinstance(evidence, list):
        safe_evidence = [_summary_text(line, 500) for line in evidence if isinstance(line, str) and line.strip()][:8]
        if safe_evidence:
            lines.extend(["### Relevant evidence", "", *[f"- {line}" for line in safe_evidence], ""])
    fixes = analysis.get("suggested_solution")
    if isinstance(fixes, str):
        fixes = [fixes]
    if isinstance(fixes, list):
        safe_fixes = [_summary_text(item) for item in fixes if isinstance(item, str) and item.strip()][:8]
        if safe_fixes:
            lines.extend(["### Recommended fix", "", *[f"- {item}" for item in safe_fixes], ""])
    confidence = analysis.get("confidence")
    if isinstance(confidence, (int, float)) and not isinstance(confidence, bool):
        lines.extend([f"**Confidence:** {max(0, min(100, round(float(confidence) * 100)))}%", ""])
    provider = analysis.get("provider")
    model = analysis.get("model")
    provider_parts = [_summary_text(item, 120) for item in (provider, model) if isinstance(item, str) and item.strip()]
    if provider_parts:
        lines.extend([f"**AI provider:** {' · '.join(provider_parts)}", ""])
    elif analysis.get("analysis_source") == "rules":
        lines.extend(["**Analysis method:** Rule based", ""])
    return "\n".join(lines).rstrip() + "\n"


def append_summary(path: str | Path, markdown: str) -> None:
    if not path:
        return
    with Path(path).open("a", encoding="utf-8") as output:
        output.write(markdown)
        output.write("\n")


def main(env: dict[str, str] | None = None, opener: Callable = _open_https) -> int:
    env = env or dict(os.environ)
    summary_path = env.get("GITHUB_STEP_SUMMARY", "")
    if not should_submit(env.get("JOB_STATUS", "")):
        return 0
    base_url = env.get("PROJECT_K_API_URL", "").strip()
    token = env.get("PROJECT_K_INGEST_TOKEN", "").strip()
    if not base_url or not token:
        append_summary(summary_path, "## Project K automatic failure analysis\n\nSubmission skipped: configure the existing `PROJECT_K_API_URL` variable and `PROJECT_K_INGEST_TOKEN` secret.")
        return 0
    try:
        log_path = Path(env.get("PIPELINE_LOG_PATH", ""))
        log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
        payload = build_payload(log_text, env)
        if payload is None:
            append_summary(summary_path, "## Project K automatic failure analysis\n\nSubmission skipped: no useful command output was captured.")
            return 0
        result = submit_payload(base_url, token, payload, opener=opener)
        append_summary(summary_path, format_summary(result))
    except SubmissionError as error:
        messages = {
            "authentication": "The backend rejected the configured ingestion credential (HTTP 401/403).",
            "backend_unavailable": "The backend could not be reached after safe retries.",
            "invalid_backend_url": "Submission skipped because PROJECT_K_API_URL is invalid or not HTTPS.",
            "invalid_backend_response": "The backend returned an invalid analysis response.",
            "backend_rejected_request": "The backend rejected the failure payload.",
            "invalid_workflow_metadata": "Submission skipped because required workflow metadata was invalid.",
        }
        append_summary(summary_path, "## Project K automatic failure analysis\n\n" + messages.get(error.code, "Project K submission failed."))
    except OSError:
        append_summary(summary_path, "## Project K automatic failure analysis\n\nSubmission skipped because captured command output was unavailable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
