import pytest
from app.analyzer import analyze_log

@pytest.mark.parametrize(("line", "category"), [
    ("ModuleNotFoundError: No module named pandas", "Dependency Error"),
    ("npm ERR! code E404", "Dependency Error"),
    ("src/a.ts:3:2 error TS2322", "TypeScript Error"),
    ("failed to solve: COPY failed", "Docker Build Error"),
    ("pull access denied for private/image", "Docker Image Error"),
    ("Permission denied (publickey)", "Git Authentication Error"),
    ("CONFLICT (content): merge conflict", "Git Merge Conflict"),
    ("DATABASE_URL not set", "Configuration Error"),
    ("Address already in use", "Port Conflict"),
    ("FAILED tests/test_api.py::test_x", "Test Failure"),
    ("PermissionError: Permission denied", "Permission Error"),
    ("MemoryError: allocation failed", "Memory Error"),
    ("No space left on device", "Storage Error"),
    ("Connection timed out", "Network Error"),
    ("YAMLSyntaxError: invalid yaml", "Configuration Error"),
    ("tool: command not found", "Command Error"),
])
def test_known_error_patterns(line, category):
    result = analyze_log(line)
    assert result["failure_category"] == category
    assert result["sufficient"] is True
    assert result["analysis_source"] == "rules"

def test_unknown_error_is_not_confident():
    result = analyze_log("runner exited with a strange internal condition")
    assert result["sufficient"] is False
    assert result["confidence"] == 0

def test_empty_log():
    assert analyze_log(" ")["status"] == "analysis_failed"
