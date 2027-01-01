import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import project_k_ci_notify as notify


WORKFLOW = ROOT / ".github" / "workflows" / "project-k-ci.yml"
ENV = {
    "REPOSITORY": "owner/private-repo",
    "WORKFLOW_NAME": "Project K CI",
    "WORKFLOW_RUN_ID": "123456",
    "RUN_NUMBER": "42",
    "RUN_ATTEMPT": "2",
    "BRANCH_NAME": "feature/fix",
    "COMMIT_SHA": "a" * 40,
    "JOB_NAME": "build-and-test",
    "EVENT_TYPE": "push",
}


class Response:
    status = 200

    def __init__(self, result):
        self.result = result

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.result).encode()


def sample_result():
    return {"metadata": {"repository": "owner/private-repo", "workflow_name": "Project K CI", "job_name": "build-and-test"},
            "analysis": {"analysis_completed": True, "failure_category": "Dependency Failure",
                         "likely_root_cause": "The package could not be resolved.",
                         "matched_lines": ["ERROR: no matching distribution found"],
                         "suggested_solution": ["Check the package name and index."], "confidence": 0.84,
                         "provider": "gemini", "model": "gemini-flash"}}


def test_successful_job_is_not_submitted():
    assert not notify.should_submit("success")
    assert not notify.should_submit("cancelled")
    assert notify.should_submit("failure")


def test_workflow_notifies_only_on_failure_and_callback_cannot_change_job_result():
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["build-and-test"]["steps"]
    notify_step = next(step for step in steps if step.get("name", "").startswith("Analyze failure"))
    assert notify_step["if"] == "${{ failure() }}"
    assert notify_step["continue-on-error"] == "true"
    assert "${{ secrets.PROJECT_K_INGEST_TOKEN }}" in notify_step["env"]["PROJECT_K_INGEST_TOKEN"]
    assert "${{ vars.PROJECT_K_API_URL }}" in notify_step["env"]["PROJECT_K_API_URL"]
    build_script = "\n".join(step.get("run", "") for step in steps)
    assert "npm --prefix frontend ci" in build_script
    assert "env PYTHONPATH=backend python -m pytest -q backend/tests" in build_script


def test_payload_contains_required_workflow_metadata_and_redacts_secrets():
    payload = notify.build_payload("password=super-secret\nBearer ghp_" + "A" * 30, ENV,
                                   datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert payload["workflow_run_id"] == "123456"
    assert payload["run_attempt"] == 2
    assert payload["workflow_status"] == "failure"
    assert "super-secret" not in payload["log_text"]
    assert "ghp_" + "A" * 30 not in payload["log_text"]


@pytest.mark.parametrize("text", ["", " \n\t "])
def test_missing_or_empty_logs_are_not_submitted(text):
    assert notify.build_payload(text, ENV) is None


def test_large_log_is_bounded_and_keeps_final_output():
    log = "start\n" + ("x" * (notify.MAX_LOG_BYTES + 100)) + "\nFINAL FAILURE LINE"
    excerpt = notify.bounded_log(log)
    assert len(excerpt.encode()) <= notify.MAX_LOG_BYTES
    assert "FINAL FAILURE LINE" in excerpt
    assert "earlier output omitted" in excerpt


def test_submission_posts_payload_and_returns_actual_analysis():
    seen = {}

    def opener(request, timeout):
        seen["url"] = request.full_url
        seen["authorization"] = request.get_header("Authorization")
        seen["payload"] = json.loads(request.data)
        seen["timeout"] = timeout
        return Response(sample_result())

    result = notify.submit_payload("https://project-k.example", "ingest-secret", {"log_text": "failed"}, opener, lambda _: None)
    assert result["analysis"]["failure_category"] == "Dependency Failure"
    assert seen["url"] == "https://project-k.example/api/github/workflow-failure"
    assert seen["authorization"] == "Bearer ingest-secret"
    assert seen["payload"] == {"log_text": "failed"}
    assert seen["timeout"] == 105


def test_http_backend_urls_are_rejected_before_submission():
    with pytest.raises(notify.SubmissionError) as error:
        notify.submit_payload("http://project-k.example", "token", {}, lambda *_: pytest.fail("network called"))
    assert error.value.code == "invalid_backend_url"


def test_backend_unavailable_retries_three_times_without_leaking_error():
    calls = []

    def opener(*_args):
        calls.append(1)
        raise URLError("private detail")

    with pytest.raises(notify.SubmissionError) as error:
        notify.submit_payload("https://project-k.example", "token", {}, opener, lambda _: None)
    assert error.value.code == "backend_unavailable"
    assert len(calls) == notify.MAX_ATTEMPTS
    assert "private detail" not in str(error.value)


def test_authentication_failure_is_not_retried_and_has_safe_summary_code():
    calls = []

    def opener(*_args):
        calls.append(1)
        raise HTTPError("https://project-k.example", 401, "private body", {}, None)

    with pytest.raises(notify.SubmissionError) as error:
        notify.submit_payload("https://project-k.example", "token", {}, opener, lambda _: None)
    assert error.value.code == "authentication"
    assert len(calls) == 1


def test_invalid_response_is_reported_without_response_contents():
    with pytest.raises(notify.SubmissionError) as error:
        notify.submit_payload("https://project-k.example", "token", {}, lambda *_: Response({"oops": "secret body"}), lambda _: None)
    assert error.value.code == "invalid_backend_response"
    assert "secret body" not in str(error.value)


def test_summary_uses_returned_fields_and_escapes_untrusted_markup():
    result = sample_result()
    result["analysis"]["likely_root_cause"] = "<script>alert(1)</script>"
    summary = notify.format_summary(result)
    assert "Dependency Failure" in summary
    assert "Relevant evidence" in summary
    assert "Check the package name and index." in summary
    assert "84%" in summary and "gemini-flash" in summary
    assert "&lt;script&gt;" in summary
    assert "<script>" not in summary
    assert "raw log" not in summary.lower()


def test_main_adds_safe_summary_when_credentials_are_not_configured(tmp_path):
    summary_path = tmp_path / "summary.md"
    env = {"JOB_STATUS": "failure", "GITHUB_STEP_SUMMARY": str(summary_path)}
    assert notify.main(env) == 0
    assert "configure the existing" in summary_path.read_text(encoding="utf-8")
