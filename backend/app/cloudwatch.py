"""Best-effort CloudWatch custom metrics. No log text or secret values are accepted."""
import logging
from app import config

logger = logging.getLogger("project_k.cloudwatch")

def publish_metrics(metrics: list[dict], client=None) -> bool:
    if not config.AWS_CLOUDWATCH_ENABLED or not metrics:
        return False
    safe_data = []
    for metric in metrics:
        name = metric.get("name")
        value = metric.get("value")
        if not isinstance(name, str) or not name.replace("_", "").isalnum() or not isinstance(value, (int, float)):
            continue
        item = {"MetricName": name, "Value": float(value), "Unit": metric.get("unit", "Count")}
        dimensions = metric.get("dimensions", {})
        if dimensions:
            item["Dimensions"] = [{"Name": key, "Value": value} for key, value in dimensions.items()
                                  if key in {"Provider", "Source"} and isinstance(value, str)][:2]
        safe_data.append(item)
    if not safe_data:
        return False
    try:
        if client is None:
            import boto3
            client = boto3.client("cloudwatch", region_name=config.AWS_REGION)
        for start in range(0, len(safe_data), 1000):
            client.put_metric_data(Namespace=config.AWS_CLOUDWATCH_NAMESPACE,
                                   MetricData=safe_data[start:start + 1000])
        return True
    except Exception as exc:
        logger.warning("CloudWatch metric publishing failed error_type=%s", type(exc).__name__)
        return False
