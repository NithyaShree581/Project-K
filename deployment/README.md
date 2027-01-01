# Project K AWS deployment

`ec2/` contains the single-instance Ubuntu 24.04 deployment, systemd service, NGINX bootstrap and HTTPS template. The service listens on loopback port 8000; NGINX serves the built dashboard and proxies API requests. It uses one Uvicorn worker because GitHub analysis summaries are held temporarily in process memory. Set `/etc/project-k/project-k.env` to mode `0600`; never copy `backend/.env` to the instance. The example HTTP site is suitable for initial smoke checks only. Once a domain points to the instance, install Certbot, obtain a certificate, render `project-k-https.conf.template`, set `PROJECT_K_PUBLIC_URL` and the exact HTTPS CORS origin, then enable GitHub ingestion with a fresh token stored in Parameter Store. Never configure GitHub Actions with an HTTP URL.

The instance profile should attach `AmazonSSMManagedInstanceCore` and the rendered `application-policy.template.json`. The raw-log policy allows object access only under `raw-logs/`; no policy grants access to stored analysis results. The optional Parameter Store policy is separate. With the supplied S3 lifecycle rule, raw logs expire after 30 days. The CloudWatch agent collects only service logs and host metrics; application metrics use the `Project-K/Application` namespace.

The VS Code extension in `vscode-extension/` sends current file, selected text, or pasted log content to the existing FastAPI upload and analyze endpoints. Configure `projectK.apiUrl`; remote servers should use HTTPS.

The application no longer publishes SNS notifications. The `Project-K-Alerts` SNS topic is retained because the existing CloudWatch CPU and analysis-failure alarms target it. No SNS topic, subscription, policy, alarm action, or IAM permission is changed by the notification code removal.
