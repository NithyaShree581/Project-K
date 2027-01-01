from fastapi.testclient import TestClient
from app import main

USER_TOKENS = {"alice": "user-token-alice-" + "a" * 32, "bob": "user-token-bob-" + "b" * 32}

def manual_client(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main.config, "PROJECT_K_USER_TOKENS", USER_TOKENS)
    return TestClient(main.app)

def test_upload_and_rule_analysis(monkeypatch, tmp_path):
    client = manual_client(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {USER_TOKENS['alice']}"}
    uploaded = client.post("/api/logs/upload", files={"file": ("build.log", b"ModuleNotFoundError: No module named pandas", "text/plain")}, headers=headers)
    assert uploaded.status_code == 200
    failure_id = uploaded.json()["failure_id"]
    response = client.post(f"/api/logs/{failure_id}/analyze", headers=headers)
    assert response.status_code == 200
    assert response.json()["analysis"]["failure_category"] == "Dependency Error"
    assert response.json()["failure_id"] == failure_id

def test_invalid_upload_type(monkeypatch):
    monkeypatch.setattr(main.config, "PROJECT_K_USER_TOKENS", USER_TOKENS)
    response = TestClient(main.app).post("/api/logs/upload", files={"file": ("build.exe", b"x", "application/octet-stream")},
                                      headers={"Authorization": f"Bearer {USER_TOKENS['alice']}"})
    assert response.status_code == 400

def test_health():
    assert TestClient(main.app).get("/health").json()["status"] == "healthy"

def test_unknown_log_is_returned_without_api_keys(monkeypatch, tmp_path):
    client = manual_client(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {USER_TOKENS['alice']}"}
    uploaded = client.post("/api/logs/upload", files={"file": ("build.log", b"runner stopped with an unfamiliar condition", "text/plain")}, headers=headers)
    response = client.post(f"/api/logs/{uploaded.json()['failure_id']}/analyze", headers=headers)
    assert response.status_code == 200
    assert response.json()["analysis"]["analysis_completed"] is False

def test_manual_routes_require_a_configured_user_token(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main.config, "PROJECT_K_USER_TOKENS", {})
    client = TestClient(main.app)
    unavailable = client.get("/api/auth/session")
    assert unavailable.status_code == 503
    monkeypatch.setattr(main.config, "PROJECT_K_USER_TOKENS", USER_TOKENS)
    missing = client.get("/api/auth/session")
    invalid = client.get("/api/auth/session", headers={"Authorization": "Bearer wrong-token"})
    valid = client.get("/api/auth/session", headers={"Authorization": f"Bearer {USER_TOKENS['alice']}"})
    assert missing.status_code == invalid.status_code == 401
    assert valid.json() == {"user_id": "alice"}

def test_manual_log_is_scoped_to_authenticated_user(monkeypatch, tmp_path):
    client = manual_client(monkeypatch, tmp_path)
    alice_headers = {"Authorization": f"Bearer {USER_TOKENS['alice']}"}
    bob_headers = {"Authorization": f"Bearer {USER_TOKENS['bob']}"}
    uploaded = client.post("/api/logs/upload", files={"file": ("build.log", b"ModuleNotFoundError: missing", "text/plain")}, headers=alice_headers)
    failure_id = uploaded.json()["failure_id"]
    assert client.post(f"/api/logs/{failure_id}/analyze", headers=bob_headers).status_code == 404
    assert client.post(f"/api/logs/{failure_id}/analyze", headers=alice_headers).status_code == 200

def github_payload(run_id="720001", **overrides):
    value = {
        "log_text": "ModuleNotFoundError: No module named pandas",
        "repository": "NithyaShree581/Project-K",
        "workflow_name": "Project K CI",
        "workflow_run_id": run_id,
        "run_number": 14,
        "run_attempt": 1,
        "branch": "main",
        "commit_sha": "0123456789abcdef0123456789abcdef01234567",
        "commit_message": "Update build dependencies",
        "job_name": "Build and test",
        "workflow_status": "failure",
        "event_type": "push",
        "timestamp": "2027-01-01T12:00:00Z",
    }
    value.update(overrides)
    return value

def github_client(monkeypatch, token="local-ingest-test-token"):
    monkeypatch.setattr(main.config, "PROJECT_K_INGEST_TOKEN", token)
    with main._github_lock:
        main._github_results.clear()
        main._github_inflight.clear()
    return TestClient(main.app)

def test_github_ingestion_valid_metadata_and_rule_analysis(monkeypatch):
    client = github_client(monkeypatch)
    response = client.post("/api/github/workflow-failure", json=github_payload(),
                           headers={"Authorization": "Bearer local-ingest-test-token"})
    assert response.status_code == 200
    value = response.json()
    assert value["analysis"]["failure_category"] == "Dependency Error"
    assert value["metadata"]["branch"] == "main"
    assert value["metadata"]["workflow_url"] == "https://github.com/NithyaShree581/Project-K/actions/runs/720001"

def test_github_ingestion_redacts_log_secrets_before_returning_lines(monkeypatch):
    client = github_client(monkeypatch)
    token = "ghp_abcdefghijklmnopqrstuvwxyz123456"
    payload = github_payload("720011", log_text=f"ModuleNotFoundError: missing package token={token}")
    result = client.post("/api/github/workflow-failure", json=payload,
                         headers={"Authorization": "Bearer local-ingest-test-token"}).json()
    assert token not in str(result)
    assert "[REDACTED_GITHUB_TOKEN]" in str(result)

def test_github_ingestion_rejects_bad_auth(monkeypatch):
    response = github_client(monkeypatch).post("/api/github/workflow-failure", json=github_payload())
    assert response.status_code == 401

def test_github_ingestion_disabled_without_token(monkeypatch):
    monkeypatch.setattr(main.config, "PROJECT_K_INGEST_TOKEN", "")
    response = TestClient(main.app).post("/api/github/workflow-failure", json=github_payload(),
                                         headers={"Authorization": "Bearer anything"})
    assert response.status_code == 503

def test_github_ingestion_rejects_missing_or_invalid_metadata(monkeypatch):
    client = github_client(monkeypatch)
    headers = {"Authorization": "Bearer local-ingest-test-token"}
    payload = github_payload()
    del payload["workflow_name"]
    missing = client.post("/api/github/workflow-failure", json=payload, headers=headers)
    invalid = client.post("/api/github/workflow-failure", json=github_payload(commit_sha="bad"), headers=headers)
    assert missing.status_code == 422
    assert invalid.status_code == 422

def test_github_ingestion_rejects_empty_and_oversized_logs(monkeypatch):
    client = github_client(monkeypatch)
    headers = {"Authorization": "Bearer local-ingest-test-token"}
    empty = client.post("/api/github/workflow-failure", json=github_payload(log_text=""), headers=headers)
    monkeypatch.setattr(main, "MAX_FILE_SIZE", 20)
    too_large = client.post("/api/github/workflow-failure", json=github_payload(), headers=headers)
    assert empty.status_code == 422
    assert too_large.status_code == 413

def test_github_duplicate_run_uses_cached_result(monkeypatch):
    client = github_client(monkeypatch)
    calls = {"count": 0}
    original = main._analyze_text
    def counted(failure_id, log_text, source="manual"):
        calls["count"] += 1
        return original(failure_id, log_text, source)
    monkeypatch.setattr(main, "_analyze_text", counted)
    headers = {"Authorization": "Bearer local-ingest-test-token"}
    first = client.post("/api/github/workflow-failure", json=github_payload("720002"), headers=headers)
    duplicate = client.post("/api/github/workflow-failure", json=github_payload("720002"), headers=headers)
    assert first.status_code == duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert first.json()["failure_id"] == duplicate.json()["failure_id"]
    assert calls["count"] == 1

def test_github_result_listing_is_not_exposed_without_user_authorization(monkeypatch):
    github_client(monkeypatch)
    response = TestClient(main.app).get("/api/github/workflow-failures")
    assert response.status_code == 404

def test_github_ai_result_uses_same_analysis_function(monkeypatch):
    github_client(monkeypatch)
    def fake_ai(failure_id, log_text, matched_lines):
        return {"failure_id": failure_id, "analysis_completed": True, "failure_category": "Complex Build",
                "detected_error": "custom compiler diagnostic", "likely_root_cause": "Mock diagnosis",
                "suggested_solution": ["Check compiler config"], "confidence": 0.7,
                "analysis_source": "ai", "provider": "gemini", "model": "configured-model",
                "attempts": [], "matched_lines": matched_lines}
    monkeypatch.setattr(main, "analyze_with_ai", fake_ai)
    result = main._analyze_text("github-ai-id", "custom compiler diagnostic")
    assert result["analysis_source"] == "ai"
    assert result["provider"] == "gemini"

def test_github_provider_failure_is_returned_without_raising(monkeypatch):
    github_client(monkeypatch)
    def unavailable(failure_id, log_text, matched_lines):
        return {"failure_id": failure_id, "analysis_completed": False, "failure_category": "Unknown Error",
                "detected_error": "AI analysis unavailable", "likely_root_cause": "No provider completed.",
                "suggested_solution": ["Review the captured log."], "confidence": 0,
                "analysis_source": "rules", "provider": None, "model": None, "attempts": [],
                "matched_lines": matched_lines}
    monkeypatch.setattr(main, "analyze_with_ai", unavailable)
    payload = github_payload("720003", log_text="runner exited under an unfamiliar condition")
    response = TestClient(main.app).post("/api/github/workflow-failure", json=payload,
                                         headers={"Authorization": "Bearer local-ingest-test-token"})
    assert response.status_code == 200
    assert response.json()["analysis"]["analysis_completed"] is False
