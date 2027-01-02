# Project K — CI/CD Pipeline Failure Analyzer

Project K analyzes failed build and test output, identifies likely causes, and suggests practical next steps. Developers can use the React dashboard or the VS Code extension; both call the same FastAPI analysis backend. GitHub Actions can submit selected command output automatically.

## Architecture

```text
React dashboard ─────────────┐
VS Code extension ───────────┼─> FastAPI -> Python rules -> Gemini Flash -> Gemini Flash-Lite -> Groq GPT-OSS 20B
GitHub Actions captured logs ┘                         └─> structured analysis -> calling interface
```

Rules run first. Known failures return without a model call. Ambiguous failures use the backend orchestrator and its bounded retry and failover policy. Provider keys stay in the backend environment. The frontend calls FastAPI only.

## Features

- Drag and drop or select `.txt` and `.log` files, with size checks and upload progress.
- Structured root cause, fix suggestions, confidence, source, model attempts, and matched lines.
- GitHub Actions workflow metadata and links to the source run.
- Backend and provider configuration status based on `/health`.
- Manual session activity held in browser memory; automatic GitHub analysis is returned to its originating run summary.
- The React dashboard displays results directly. The VS Code extension uses native editor notifications and a persistent **Project K Analysis** output channel.
- SNS is not part of application analysis or editor notifications. Existing AWS SNS topics and CloudWatch alarm actions are managed separately and remain untouched.

## Run locally

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Edit `backend/.env` to add `GEMINI_API_KEY` and/or `GROQ_API_KEY`. Leave them blank to use rule-based analysis without AI. Set `PROJECT_K_USER_TOKENS_JSON` to a JSON map of unique, at-least-32-character personal tokens for manual API access, and set `PROJECT_K_INGEST_TOKEN` to a separate random value for GitHub workflow ingestion. To generate each token locally:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Keep generated values in `backend/.env` or a secret manager, and give each user only their own token. The dashboard keeps its token in tab memory; VS Code uses SecretStorage. Rotate or revoke a user by changing/removing their map entry and restarting the backend. Do not commit any token.

Never commit `.env`. The root `.gitignore` excludes it.

### Frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

The default API address is `http://127.0.0.1:8000`. Set `VITE_API_URL` before starting Vite to use a different backend origin. The same value is bundled into the frontend, so it must never contain a credential.

The dashboard blocks log uploads unless the backend is HTTPS or loopback. The current public HTTP dashboard is static only: NGINX rejects `/api/` and `/health` until HTTPS is configured. See the dated deployment snapshot for the observed public IP; verify it again before configuring DNS.

### VS Code extension

For local extension development, open `vscode-extension/` in VS Code and press **F5** to launch an Extension Development Host. To create an installable VSIX, run these commands from that folder:

```powershell
npx --yes @vscode/vsce package
code --install-extension .\project-k-pipeline-analyzer-1.0.0.vsix
```

Share the generated VSIX with another developer; install it with `code --install-extension <path-to-vsix>` or VS Code's **Install from VSIX...** command. Project K is not published on the VS Code Marketplace.

Set `projectK.apiUrl` in VS Code settings. Use `http://127.0.0.1:8000` or another loopback URL for local development, and an HTTPS URL for remote use. The extension refuses to send logs or a token to the deployed HTTP endpoint. **Project K: Set Backend Token** stores the user's individual backend token in VS Code SecretStorage and sends it only over HTTPS. **Project K: Clear Backend Token** removes it. The GitHub Actions ingestion token is separate and must not be reused here.

After analysis, the extension shows a native VS Code notification and appends structured details to **Project K Analysis**. Use the notification's **View Results** action or open the output channel later. It includes returned category, detected error, root cause, matched evidence, suggested fixes, confidence, and provider/model when present.

## Manual log upload

Open the dashboard, drop or choose a `.txt`/`.log` file, then select **Upload and analyze**. FastAPI validates and stores the upload under `backend/uploads/`, generates the failure ID, and returns the response from the shared analyzer. The UI reports file validation, request errors, and upload progress. The maximum upload size comes from `AI_MAX_LOG_SIZE_MB` through `/health`.

## GitHub Actions integration

The example workflow at `.github/workflows/project-k-ci.yml` runs on pushes to `main`, pull requests, and manual dispatch. It captures selected backend compile/install/test and dashboard install/test/build output in a runner temporary file. Captured output is not printed into the public Actions log. A failing job sends a bounded, redacted excerpt plus run metadata to Project K over HTTPS, then adds the returned structured analysis to that run's job summary. Successful jobs do not submit logs. The workflow does not retrieve every raw GitHub Actions log.

Configure the repository:

1. In **Settings → Secrets and variables → Actions → Secrets**, add `PROJECT_K_INGEST_TOKEN` with the same random value as backend `PROJECT_K_INGEST_TOKEN`.
2. In **Settings → Secrets and variables → Actions → Variables**, add `PROJECT_K_API_URL`, for example `https://your-backend.example`. Do not include a trailing slash.
3. Make the FastAPI service reachable from GitHub Actions over HTTPS. A local `127.0.0.1` backend is not reachable from GitHub-hosted runners; use a deployed endpoint or self-hosted runner.
4. Run **Project K CI**. To verify the failure path, use **Run workflow** and enable `force_failure`; it is off by default. The callback retries temporary network and server errors up to three times. Its step is allowed to fail without changing the original build/test outcome.

The ingestion route is `POST /api/github/workflow-failure`. It requires `Authorization: Bearer <PROJECT_K_INGEST_TOKEN>` and JSON with `log_text`, repository, workflow and run IDs, run number/attempt, branch, commit SHA, job name, failed status, event type, and timestamp. The backend validates the body and log size, redacts credentials, constructs the GitHub run URL from validated repository/run identifiers, and invokes the same `_analyze_text` path as manual uploads. Duplicate submissions for the same repository, run, attempt, and job reuse the cached response while that backend process is running.

For local requests, keep the token in environment variables and do not paste it into source files:

```bash
curl --fail-with-body --request POST "$PROJECT_K_API_URL/api/github/workflow-failure" \
  --header "Authorization: Bearer $PROJECT_K_INGEST_TOKEN" \
  --header 'Content-Type: application/json' \
  --data-binary @workflow-failure.json
```

The JSON file uses the same field names as the Actions workflow. A minimal example is:

```json
{
  "log_text": "ModuleNotFoundError: No module named pandas",
  "repository": "owner/repository",
  "workflow_name": "Project K CI",
  "workflow_run_id": "123456789",
  "run_number": 12,
  "run_attempt": 1,
  "branch": "main",
  "commit_sha": "0123456789abcdef0123456789abcdef01234567",
  "commit_message": "Run backend tests",
  "job_name": "build-and-test",
  "workflow_status": "failure",
  "event_type": "push",
  "timestamp": "2027-01-01T12:00:00Z"
}
```

The workflow reports failure even if the Project K ingestion callback cannot be delivered: that step is allowed to fail without changing the prior build/test result. This matters for fork pull requests, where GitHub does not provide repository secrets to the workflow.

## Dashboard data and retention

Manual activity is held in React memory for the open browser session. The GitHub workflow summary is written to the originating Actions run, where GitHub repository permissions control access. Project K keeps only temporary in-process data for deduplication; no unauthenticated result-list endpoint is exposed. Restarting the backend clears deduplication state. Multiple backend processes or instances do not share state, and an upstream AI call that completed while its response was lost cannot be guaranteed exactly once.

Manual activity is held in browser memory. Raw logs are stored under separate per-user paths (S3 when enabled, local filesystem otherwise); the backend returns analysis directly to the authenticated caller and does not persist analysis results. Automatic results remain in GitHub run summaries.

## Security and authentication status

The GitHub ingestion route uses a separate bearer token and constant-time comparison. Generate a token with `python -c "import secrets; print(secrets.token_urlsafe(32))"`; store it as backend `PROJECT_K_INGEST_TOKEN` and GitHub Actions secret of the same name. Rotate by changing both together, then restart the backend if the value is in its environment file. Revoke by removing it from both places. Never use this token as a person’s login credential.

Manual dashboard and VS Code access use individually provisioned high-entropy bearer tokens. Configure `PROJECT_K_USER_TOKENS_JSON` as a JSON object from opaque user IDs to unique tokens at least 32 characters long, for example `{"alice":"<generated token>"}`. The dashboard keeps the token in React memory for its open tab; VS Code keeps it in SecretStorage. FastAPI validates it for upload and analysis and places each user's raw logs in a separate storage scope, so another configured user cannot analyze that log ID. No user token is shared across accounts, and the GitHub ingestion token is separate. Tokens do not expire automatically; an administrator rotates or revokes them by changing/removing the user's map entry and restarting the backend. The optional SSM integration can store `PROJECT_K_USER_TOKENS_JSON` as a SecureString.

This is admin-managed token authentication, not a hosted identity platform: there is no self-service signup, password reset, MFA, or automatic expiration. User creation, secure token delivery, rotation, and revocation require an administrator. CORS and UUID log IDs are not authentication. The service does not expose a workflow-result listing API, and GitHub's own repository permissions protect run summaries.

No cookies are used. Production CORS should list only the dashboard origin, production host checks use `APP_ALLOWED_HOSTS`, and the NGINX deployment config applies an API request limit. Keep user, provider, and ingestion credentials in private environment configuration or the optional AWS Parameter Store integration, and never put them in the frontend bundle.

## HTTPS deployment readiness

The initial NGINX HTTP site serves the static dashboard and ACME challenge but rejects API and health routes. The TLS template and Certbot procedure, including HTTP-to-HTTPS redirects, exact CORS and host settings, renewal check, and the domain value you must supply, are in [deployment/README.md](deployment/README.md). No domain is assumed. Remote clients reject insecure HTTP for log uploads. EC2 is running; the dated deployment snapshot records the observed address and current AWS state.

The live read-only audit found the CPU and analysis-failure alarms both `OK` and targeting `Project-K-Alerts`; the topic had no subscriptions. The Project K instance role, raw-log bucket protections, CloudWatch retention and SSM connectivity were also checked. No AWS resources were deleted or changed beyond the NGINX HTTP API lockdown. The dated [deployment snapshot](deployment/README.md#live-verification-snapshot-2027-01-02) distinguishes live state from checked-in templates and records cost limitations.

## Tests

```powershell
cd backend
python -m pytest -q
cd ..\frontend
npm test
npm run build
```

The GitHub workflow runs the backend test suite with `PYTHONPATH=backend` from the repository root so imports match the backend package layout.

Backend AI and CI notification tests use mocks and need no paid credentials or live Project K service. Frontend service tests use Node's built-in test runner and mock browser networking.

Extension checks use Node's built-in test runner and mocked VS Code APIs:

```powershell
cd vscode-extension
node --check extension.js
node --check extension-core.js
node --test extension.test.js
```

## Known limitations

- The workflow reports selected command output only; GitHub's complete job logs are not fetched.
- Automatic notification requires a reachable HTTPS backend. The deployed HTTP endpoint is intentionally rejected by the CI sender.
- Automatic results are not fetched into the dashboard or extension because Project K has no GitHub repository authorization integration.
- Provider progress is shown after the backend returns its actual attempts; no fake live provider state is displayed.
- Temporary result and duplicate protection are process-local, not shared across workers or restarts.
- Secret redaction is best effort. Review what your CI commands print and avoid deliberately echoing credentials.
