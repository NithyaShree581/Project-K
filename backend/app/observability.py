"""Small metric mapping for request paths, analysis results, and provider attempts."""
from app.cloudwatch import publish_metrics

def analysis_metrics(analysis: dict, latency_ms: int, source: str) -> list[dict]:
    completed = bool(analysis.get("analysis_completed"))
    metrics = [
        {"name": "AnalysisRequests", "value": 1},
        {"name": "AnalysisSuccessful", "value": int(completed)},
        {"name": "AnalysisFailed", "value": int(not completed)},
        {"name": "AnalysisLatency", "value": latency_ms, "unit": "Milliseconds"},
        {"name": "RuleBasedAnalysis", "value": int(analysis.get("analysis_source") == "rules")},
        {"name": "AIAnalysis", "value": int(analysis.get("analysis_source") == "ai")},
    ]
    provider = analysis.get("provider")
    if provider:
        metrics.append({"name": "AIProviderUsage", "value": 1, "dimensions": {"Provider": str(provider)[:32]}})
    token_usage = analysis.get("token_usage")
    if isinstance(token_usage, int) and token_usage >= 0:
        metrics.append({"name": "AITokenUsage", "value": token_usage, "dimensions": {"Provider": str(provider or "unknown")[:32]}})
    previous_model = None
    retries = failovers = provider_failures = 0
    for attempt in analysis.get("attempts", []):
        model = f"{attempt.get('provider')}:{attempt.get('model')}"
        outcome = attempt.get("outcome")
        if outcome == "failed":
            provider_failures += 1
            if previous_model == model:
                retries += 1
            elif previous_model:
                failovers += 1
        if outcome == "success" and previous_model and previous_model != model:
            failovers += 1
        if outcome in {"failed", "success"}:
            previous_model = model
    metrics += [
        {"name": "AIProviderFailures", "value": provider_failures},
        {"name": "AIRetryAttempts", "value": retries},
        {"name": "AIFailoverEvents", "value": failovers},
    ]
    return metrics

def record_analysis(analysis: dict, latency_ms: int, source: str) -> None:
    publish_metrics(analysis_metrics(analysis, latency_ms, source))

def record_request_error() -> None:
    publish_metrics([{"name": "RequestErrors", "value": 1}])
