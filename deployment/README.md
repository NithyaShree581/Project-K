# Project K deployment and operations

## Current AWS layout

The repository describes one Ubuntu 24.04 EC2 instance running NGINX and a single Uvicorn worker. The worker count stays at one because request deduplication is held in process memory. The instance profile is intended to allow S3 raw-log objects under `raw-logs/`, CloudWatch log delivery and named Project K metrics. An optional, separate SSM policy reads only parameters below `/project-k/production/`. No application-analysis result database is configured.

When enabled, S3 raw logs have a 30-day lifecycle rule. CloudWatch application logs have a 7-day retention configured in the agent file. S3 storage and requests, CloudWatch log ingestion/storage, custom metrics and alarms, SNS deliveries, EBS volumes/snapshots, and a public IPv4 address or Elastic IP can continue to incur charges while an EC2 instance is stopped. A stopped instance does not run the app or CloudWatch agent. Check the AWS billing console for actual resources and current prices before cleanup. The checked-in IAM template and lifecycle file describe intended configuration; they do not prove the live account state.

The repository documentation says the existing CloudWatch CPU and analysis-failure alarms target the `Project-K-Alerts` SNS topic. This turn could not verify the live alarms or topic: the AWS CLI is installed, but its read-only SNS request could not reach the AWS sign-in endpoint. No AWS resource was changed. Inspect live alarm actions and SNS subscriptions in the AWS console before making any cleanup decision. The application does not publish SNS messages itself.

## HTTP and HTTPS NGINX configurations

`ec2/project-k-http.conf` is an initial, temporary HTTP site configuration. It includes the ACME webroot location and the API request limiter. `ec2/project-k-https.conf.template` redirects HTTP to HTTPS, serves the dashboard on TLS, proxies API calls to loopback, and applies basic response headers. `ec2/project-k-rate-limit.conf` defines an NGINX per-client API limit of 30 requests per minute with a burst of 10. The app also has a production `APP_ALLOWED_HOSTS` check, and CORS must name the dashboard's exact origin. There are no cookies or browser sessions, so CORS credentials are disabled.

The TLS template contains `__DOMAIN__` placeholders. No domain is selected in this repository. After you provide and configure a domain that resolves to the instance, apply HTTPS manually during a planned maintenance window:

1. Confirm the domain's DNS A record resolves to the instance's current public address. Do not rely on an address that can change while stopped; use the address you have already configured.
2. Start the existing EC2 instance yourself and connect with the existing approved access method. This document does not start it or create an address/resource.
3. Confirm `/etc/nginx/sites-available/project-k` is using the initial HTTP config and that port 80 is reachable for the ACME challenge.
4. Replace `DOMAIN` below with the exact domain you control and request a Let's Encrypt certificate:

   ```bash
   sudo certbot certonly --webroot -w /var/www/html -d DOMAIN
   ```

5. Render and install the TLS configuration, replacing the same placeholder in both server blocks:

   ```bash
   sudo sed 's/__DOMAIN__/DOMAIN/g' /opt/project-k-repo/deployment/ec2/project-k-https.conf.template \
     | sudo tee /etc/nginx/sites-available/project-k >/dev/null
   sudo nginx -t
   sudo systemctl reload nginx
   ```

6. Edit `/etc/project-k/project-k.env` so `PROJECT_K_PUBLIC_URL=https://DOMAIN`, `CORS_ALLOWED_ORIGINS=https://DOMAIN`, and `APP_ALLOWED_HOSTS=DOMAIN`. Keep the file root-owned and readable only by root and the `projectk` service group (for example mode `0640`), then restart `project-k`.
7. Set the GitHub Actions variable `PROJECT_K_API_URL=https://DOMAIN` and the repository secret `PROJECT_K_INGEST_TOKEN` as described in the root README. Never place tokens in NGINX config, the dashboard bundle, or source control.
8. Verify `https://DOMAIN/health`, the HTTP-to-HTTPS redirect, a dashboard upload, and GitHub Actions only after authentication is configured. Check the Certbot renewal timer and run `sudo certbot renew --dry-run`.

Before starting/restarting the backend, set `PROJECT_K_USER_TOKENS_JSON` in `/etc/project-k/project-k.env` to a JSON object of unique opaque user IDs and tokens. Generate one token per person, each at least 32 characters, for example:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Then configure a value shaped like `PROJECT_K_USER_TOKENS_JSON={"alice":"<generated token>"}` (substitute a real generated value locally; never put it in this repository). Production startup fails closed if no valid user token is configured. The dashboard asks each person to enter their own token and keeps it only in tab memory. The extension stores the same individual token in VS Code SecretStorage. FastAPI checks the token and scopes raw-log access by user. Provisioning, delivery, rotation, and revocation are administrator tasks. The optional SSM integration can read the JSON map from `/project-k/production/PROJECT_K_USER_TOKENS_JSON` as a SecureString.

This provides per-user bearer-token authentication without a database or identity-provider service, but it is not a full identity platform: no signup, password reset, MFA, or automatic token expiry exists. HTTPS, CORS, host checks, and NGINX rate limits do not replace protecting each user's credential. Do not use the GitHub ingestion token as a dashboard or extension user token.

This procedure creates no AWS resources. Let's Encrypt certificates and Certbot are free; DNS/domain registration may cost money and is outside this project.

## Runtime and secret handling

The service runs as the unprivileged `projectk` account on `127.0.0.1:8000`, with `NoNewPrivileges`, a read-only system view, and a private temporary directory. The app environment is `/etc/project-k/project-k.env`; never copy `backend/.env` to the instance. The optional SSM integration reads allowlisted provider, GitHub ingestion, and user-token configuration. It does not provide an identity provider or user administration.

Generate a GitHub ingestion token locally with:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Store the value in the backend environment (or as the SecureString `/project-k/production/PROJECT_K_INGEST_TOKEN` when the optional SSM integration and its existing narrowly scoped role policy are enabled), and in the GitHub repository secret `PROJECT_K_INGEST_TOKEN`. Store only the HTTPS base URL as the repository variable `PROJECT_K_API_URL`. To rotate, create a new random value, update the backend and GitHub secret in the same maintenance window, restart the backend if using its environment file, then remove the old value. To revoke, clear the backend configuration/parameter and remove the GitHub secret; ingestion returns unavailable and workflows safely skip analysis. Do not reuse this ingestion token for a person.

The FastAPI manual routes validate the configured individual user tokens. The dashboard keeps a token in tab memory; the extension uses VS Code SecretStorage. The backend scopes stored raw logs by authenticated user; no analysis result history is stored. Token provisioning, delivery, rotation, and revocation remain administrator tasks.

## AI provider setup

For live provider calls, configure `GEMINI_API_KEY` and/or `GROQ_API_KEY` in the private backend environment. Model and orchestration settings are documented in `backend/.env.example`: `GEMINI_PRIMARY_MODEL`, `GEMINI_FALLBACK_MODEL`, `GROQ_MODEL`, `AI_MAX_RETRIES`, `AI_RETRY_BASE_DELAY`, `AI_REQUEST_TIMEOUT`, `AI_PROVIDER_COOLDOWN`, `AI_MAX_LOG_SIZE_MB`, and `AI_MAX_OUTPUT_TOKENS`. Mocked tests verify retries, provider failover, cooldown, response validation, redaction, and rule fallback. No live provider request was made during local verification.

## Extension packaging

The extension is JavaScript and has no runtime npm dependencies. Tests use Node's built-in test runner. Packaging requires npm/npx and `@vscode/vsce`; the local session where the final checks ran had Node but did not have npm/npx, so VSIX packaging was unavailable. From `vscode-extension/`, run `npx --yes @vscode/vsce package` in an environment with npm/npx installed. The extension is not published to the Marketplace.
