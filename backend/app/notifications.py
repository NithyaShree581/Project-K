"""Optional SNS notification for failed GitHub workflow analyses."""
import logging
import re
from app import config

logger = logging.getLogger("project_k.notifications")

def notify_pipeline_failure(metadata: dict, analysis: dict, client=None) -> bool:
    if not config.AWS_SNS_ENABLED or not config.AWS_SNS_TOPIC_ARN:
        return False
    if client is None:
        try:
            import boto3
            client = boto3.client("sns", region_name=config.AWS_REGION)
        except Exception as exc:
            logger.warning("SNS client unavailable error_type=%s", type(exc).__name__)
            return False
    repository = str(metadata.get("repository", "unknown"))[:250]
    workflow = str(metadata.get("workflow_name", "unknown workflow"))[:200]
    branch = str(metadata.get("branch", "unknown"))[:255]
    commit = str(metadata.get("commit_sha", "not provided"))[:64]
    failure_id = str(analysis.get("failure_id", "not provided"))[:64]
    category = str(analysis.get("failure_category", "Unclassified"))[:200]
    cause = str(analysis.get("likely_root_cause", "No root cause returned."))[:1000]
    suggestions = analysis.get("suggested_solution", [])
    if isinstance(suggestions, str):
        suggestions = [suggestions]
    fix_summary = "\n".join(f"- {str(value)[:300]}" for value in suggestions[:3]) or "No suggested fix returned."
    link = config.PROJECT_K_PUBLIC_URL
    if link and not re.fullmatch(r"https://[^\s]+", link):
        link = ""
    message = (f"Project K detected a failed CI/CD workflow.\n\nRepository: {repository}\nWorkflow: {workflow}\n"
               f"Branch: {branch}\nCommit: {commit}\nFailure ID: {failure_id}\nCategory: {category}\n"
               f"Root cause: {cause}\nSuggested fix:\n{fix_summary}\n"
               f"Dashboard: {link or 'not configured'}")
    try:
        client.publish(TopicArn=config.AWS_SNS_TOPIC_ARN,
                       Subject=f"Project K: {repository} · {category}"[:100], Message=message)
        return True
    except Exception as exc:
        logger.warning("SNS notification failed error_type=%s", type(exc).__name__)
        return False
