from types import SimpleNamespace
from app.providers import gemini_provider

def test_gemini_sdk_retries_are_disabled(monkeypatch):
    captured = {}
    class Models:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text='{}', usage_metadata=None)
    class Client:
        def __init__(self, **kwargs): captured.update(kwargs); self.models = Models()
    monkeypatch.setattr(gemini_provider.genai, "Client", Client)
    gemini_provider.generate("key", "model", "prompt", 4, 200)
    options = captured["http_options"]
    assert options.retry_options.attempts == 1
    assert options.timeout == 4000
