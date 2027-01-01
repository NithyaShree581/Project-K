"""Optional, allow-listed Parameter Store secret loading through the AWS role."""
import logging

logger = logging.getLogger("project_k.parameter_store")
SECRET_NAMES = ("GEMINI_API_KEY", "GROQ_API_KEY", "PROJECT_K_INGEST_TOKEN", "PROJECT_K_USER_TOKENS_JSON")

def load_secret_overrides(region: str, prefix: str, client=None) -> dict[str, str]:
    if not region or not prefix:
        logger.warning("Parameter Store enabled without region or prefix")
        return {}
    try:
        if client is None:
            import boto3
            client = boto3.client("ssm", region_name=region)
        values = {}
        for key in SECRET_NAMES:
            try:
                response = client.get_parameter(Name=f"{prefix}/{key}", WithDecryption=True)
                values[key] = response["Parameter"]["Value"]
            except Exception as exc:
                code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
                logger.info("Parameter Store value unavailable name=%s error_type=%s", key, code)
        return values
    except Exception as exc:
        logger.warning("Parameter Store unavailable error_type=%s", type(exc).__name__)
        return {}
