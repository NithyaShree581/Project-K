# Project K deployment and operations

## Current AWS layout

The repository describes one Ubuntu 24.04 EC2 instance running NGINX and a single Uvicorn worker. The worker count stays at one because request deduplication is held in process memory. The instance profile is intended to allow S3 raw-log objects under `raw-logs/`, CloudWatch log delivery and named Project K metrics. An optional, separate SSM policy reads only parameters below `/project-k/production/`. No application-analysis result database is configured.

When enabled, S3 raw logs have a 30-day lifecycle rule. CloudWatch application logs have a 7-day retention configured in the agent file. S3 storage and requests, CloudWatch log ingestion/storage, custom metrics and alarms, SNS deliveries, EBS volumes/snapshots, and a public IPv4 address or Elastic IP can continue to incur charges while an EC2 instance is stopped. A stopped instance does not run the app or CloudWatch agent. Check the AWS billing console for actual resources and current prices before cleanup. The checked-in IAM template and lifecycle file describe intended configuration; they do not prove the live account state.

The live read-only audit found the existing CloudWatch CPU and analysis-failure alarms target the `Project-K-Alerts` SNS topic. The alarm state and subscription count are recorded in the dated snapshot below. No SNS topic, subscription, alarm action, IAM permission, or other AWS resource was changed. The application does not publish SNS messages itself.

## Live verification snapshot (2027-01-02)

The configured AWS CLI profile passed STS identity verification. The specified `i-020d38663e5c26f80` instance was `running` (`t3.small`) in `ap-southeast-2`; its public IP at the time was `3.106.113.20`. Refresh the AWS CLI session and re-read the address before each later deployment. SSM reported the instance `Online`. The attached volume was encrypted 20 GiB `gp3`; the instance profile was `Project-K-EC2-Profile` with role `Project-K-EC2-Role`. That role had the AWS-managed `AmazonSSMManagedInstanceCore` policy and the inline `ProjectKApplicationAccess` policy. The inline policy scoped raw-log reads/writes and listing to the Project K bucket prefix, log delivery to `/project-k/application`, and metric publication to `Project-K/Application` and `Project-K/Host`.

The attached security group allowed inbound TCP 80 and 443 from `0.0.0.0/0` and allowed all outbound traffic. No Elastic IP was associated with the instance, so its public IPv4 can change on stop/start. NGINX and the backend were active, NGINX syntax validation passed, and loopback `/health` returned healthy. The live HTTP site initially proxied API calls. Through SSM, the prior NGINX file was backed up as `/root/project-k-nginx-pre-http-lockdown-20270101T194244Z.conf` and the HTTP API and health locations were set to return 444; NGINX validated and reloaded. Subsequent external and SSM checks returned an empty reply for `POST /api/logs/upload` and `/health`, while the static dashboard root returned HTTP 200. No log or credential was sent in those probes. The effective NGINX config had no TLS listener; the public static page is still HTTP-only and there is no verified certificate or HTTPS application URL. The deployed source checkout was `d92c092`, behind the latest repository commit. Its production environment had no public URL, per-user tokens, GitHub ingestion token, Gemini key, or Groq key configured. The checked-in production config at `d829bed` fails closed without per-user tokens; do not deploy that backend until the token map and required HTTPS host settings are provisioned.

No real domain was found in the checked-in deployment config or the live parameter-name listing. Once you supply a domain you control, configure its A record to the then-current public IP, open inbound TCP 80 and 443 (both are currently allowed by the security group), obtain the Let's Encrypt certificate, and install the HTTPS template. Do not add an AAAA record unless IPv6 is separately configured and verified. A domain can cost money; certificate issuance is free. An HTTPS deployment requires EC2 running and incurs normal instance/network charges while running.

The raw-log bucket `project-k-raw-logs-084767318932-ap-southeast-2` had an enabled 30-day `raw-logs/` expiration rule, AES256 server-side encryption, all four S3 public-access-block flags enabled, and no bucket policy. Bucket versioning was not enabled. The `/project-k/application` CloudWatch log group had 7-day retention and reported zero stored bytes at check time. The `Project-K-Analysis-Failures` and `Project-K-High-CPU` alarms were both `OK` and targeted `Project-K-Alerts`; that topic had no subscriptions at check time. SSM reported no parameters under `/project-k/production`. The volume source snapshot `snap-0a040da7dda469983` was completed, 8 GiB, and owned by the Canonical Ubuntu publisher account rather than the Project K account.

Cost Explorer's `Project=Project-K` tag filter returned `$0.00` for December 2026 and January 1, 2027 at check time. The instance was running, so this is not evidence that the deployment has no cost. The Cost Allocation Tags API denied access to the current role, and the result may reflect billing delay or inactive cost allocation. The running `t3.small` incurs compute charges; the 20 GiB EBS volume, automatically assigned public IPv4, S3 storage/requests, CloudWatch alarms/metrics/log storage, and any SNS delivery incur service-specific charges. The Ubuntu source snapshot is owned by Canonical, not the Project K account. A stopped instance stops compute charges but does not stop charges for attached EBS, public IPv4, S3, CloudWatch, or SNS. Check Cost Explorer/Billing again after data refresh for actual totals.

## HTTP and HTTPS NGINX configurations

`ec2/project-k-http.conf` is an initial, temporary HTTP site configuration. It can serve the static dashboard and ACME webroot challenge, but rejects `/api/` and `/health`; it does not proxy log uploads or authentication over HTTP. `ec2/project-k-https.conf.template` redirects domain HTTP to HTTPS, serves the dashboard on TLS, proxies API calls to loopback, and applies basic response headers. `ec2/project-k-rate-limit.conf` defines an NGINX per-client API limit of 30 requests per minute with a burst of 10. The app also has a production `APP_ALLOWED_HOSTS` check, and CORS must name the dashboard's exact origin. There are no cookies or browser sessions, so CORS credentials are disabled.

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

## Deployment rollback

Before updating the server, record the currently deployed Git commit and make root-only backups of the runtime backend, static dashboard, NGINX site file, and environment file. Keep those backups outside `/var/www` and preserve restrictive permissions on the environment backup. For example:

```bash
sudo sh -c 'umask 077; tar -C /opt/project-k -czf /root/project-k-backend-before.tgz backend; tar -C /var/www -czf /root/project-k-dashboard-before.tgz project-k; cp -a /etc/nginx/sites-available/project-k /root/project-k-nginx-before.conf; cp -a /etc/project-k/project-k.env /root/project-k-env-before'
git -C /opt/project-k-repo rev-parse HEAD
```

If validation fails, restore the backup artifacts and the recorded NGINX and environment files, then restart and check only the affected services:

```bash
sudo tar -C /opt/project-k -xzf /root/project-k-backend-before.tgz
sudo tar -C /var/www -xzf /root/project-k-dashboard-before.tgz
sudo cp -a /root/project-k-nginx-before.conf /etc/nginx/sites-available/project-k
sudo cp -a /root/project-k-env-before /etc/project-k/project-k.env
sudo nginx -t
sudo systemctl restart project-k
sudo systemctl reload nginx
curl -fsS http://127.0.0.1:8000/health
```

The environment backup contains credentials; do not display, upload, or loosen permissions on it. Remove the backup only through the approved secure cleanup process after the new deployment has been verified. This rollback changes no AWS infrastructure.
