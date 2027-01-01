from fastapi.testclient import TestClient
from app import main

def test_upload_and_rule_analysis(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    client = TestClient(main.app)
    uploaded = client.post("/api/logs/upload", files={"file": ("build.log", b"ModuleNotFoundError: No module named pandas", "text/plain")})
    assert uploaded.status_code == 200
    failure_id = uploaded.json()["failure_id"]
    response = client.post(f"/api/logs/{failure_id}/analyze")
    assert response.status_code == 200
    assert response.json()["analysis"]["failure_category"] == "Dependency Error"
    assert response.json()["failure_id"] == failure_id

def test_invalid_upload_type():
    response = TestClient(main.app).post("/api/logs/upload", files={"file": ("build.exe", b"x", "application/octet-stream")})
    assert response.status_code == 400

def test_health():
    assert TestClient(main.app).get("/health").json() == {"status": "healthy"}

def test_unknown_log_is_returned_without_api_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    client = TestClient(main.app)
    uploaded = client.post("/api/logs/upload", files={"file": ("build.log", b"runner stopped with an unfamiliar condition", "text/plain")})
    response = client.post(f"/api/logs/{uploaded.json()['failure_id']}/analyze")
    assert response.status_code == 200
    assert response.json()["analysis"]["analysis_completed"] is False
