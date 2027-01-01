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
- Session activity and GitHub result snapshots held temporarily in memory; no analysis database is used.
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

Edit `backend/.env` to add `GEMINI_API_KEY` and/or `GROQ_API_KEY`. Leave them blank to use rule-based analysis without AI. Set `PROJECT_K_INGEST_TOKEN` to a long random value for GitHub workflow ingestion. To generate one locally:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Never commit `.env`. The root `.gitignore` excludes it.

### Frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

The default API address is `http://127.0.0.1:8000`. Set `VITE_API_URL` before starting Vite to use a different backend origin. The same value is bundled into the frontend, so it must never contain a credential.

The dashboard blocks log uploads unless the backend is HTTPS or loopback. The deployed `http://3.107.85.163` endpoint is not suitable for sending pipeline logs; configure HTTPS with a domain before using it for uploads.

### VS Code extension

For local extension development, open `vscode-extension/` in VS Code and press **F5** to launch an Extension Development Host. To create an installable VSIX, run these commands from that folder:

```powershell
npx --yes @vscode/vsce package
code --install-extension .\project-k-pipeline-analyzer-1.0.0.vsix
```

Share the generated VSIX with another developer; install it with `code --install-extension <path-to-vsix>` or VS Code's **Install from VSIX...** command. Project K is not published on the VS Code Marketplace.

Set `projectK.apiUrl` in VS Code settings. Use `http://127.0.0.1:8000` or another loopback URL for local development, and an HTTPS URL for remote use. The extension refuses to send logs or a token to the deployed HTTP endpoint. If a remote reverse proxy requires a bearer token, run **Project K: Set Backend Token**; it is kept in VS Code SecretStorage and sent only over HTTPS. **Project K: Clear Backend Token** removes it. The FastAPI upload routes do not implement user login; this setting supports a token-aware HTTPS proxy. The GitHub Actions ingestion token is separate and should not be reused here.

After analysis, the extension shows a native VS Code notification and appends structured details to **Project K Analysis**. Use the notification's **View Results** action or open the output channel later. It includes returned category, detected error, root cause, matched evidence, suggested fixes, confidence, and provider/model when present.

## Manual log upload

Open the dashboard, drop or choose a `.txt`/`.log` file, then select **Upload and analyze**. FastAPI validates and stores the upload under `backend/uploads/`, generates the failure ID, and returns the response from the shared analyzer. The UI reports file validation, request errors, and upload progress. The maximum upload size comes from `AI_MAX_LOG_SIZE_MB` through `/health`.

## GitHub Actions integration

The example workflow at `.github/workflows/project-k-ci.yml` runs on pushes to `main`, pull requests, and manual dispatch. It captures output from backend compilation, dependency installation, tests, and an optional demonstration failure. On failure it submits that selected command output and run metadata. It does not retrieve or claim to include every raw GitHub Actions log.

Configure the repository:

1. In **Settings → Secrets and variables → Actions → Secrets**, add `PROJECT_K_INGEST_TOKEN` with the same random value as backend `PROJECT_K_INGEST_TOKEN`.
2. In **Settings → Secrets and variables → Actions → Variables**, add `PROJECT_K_API_URL`, for example `https://your-backend.example`. Do not include a trailing slash.
3. Make the FastAPI service reachable from GitHub Actions over HTTPS. A local `127.0.0.1` backend is not reachable from GitHub-hosted runners; use a deployed endpoint or self-hosted runner.
4. Run **Project K CI**. To verify the failure path, use **Run workflow** and enable `force_failure`; it is off by default.

The ingestion route is `POST /api/github/workflow-failure`. It requires `Authorization: Bearer <PROJECT_K_INGEST_TOKEN>` and JSON with `log_text`, repository, workflow and run IDs, run number/attempt, branch, commit SHA/message, job name, failed status, event type, and timestamp. The backend validates the body and log size, redacts credentials, constructs the GitHub run URL from validated repository/run identifiers, and invokes the same `_analyze_text` path as manual uploads.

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

Manual activity is held in React memory for the open browser session. GitHub analysis summaries are held by the backend in process memory for `GITHUB_SESSION_TTL` seconds (default one hour), capped at 50 entries, and the dashboard polls that temporary endpoint. Raw GitHub command logs are not retained by this in-memory index; they are redacted before analysis. The AI response cache is also temporary. Restarting the backend clears GitHub results and deduplication state. Multiple backend processes or instances do not share state, and an upstream AI call that completed while its response was lost cannot be guaranteed exactly once.

The backend currently has no user login system. Keep the API behind a trusted/private network or add application-level access control before exposing dashboard result endpoints to untrusted users. The ingestion token protects GitHub writes; it is never sent to the React application.

## Tests

```powershell
cd backend
python -m pytest -q
cd ..\frontend
npm test
npm run build
```

Backend AI tests use mocks and need no paid credentials. Frontend service tests use Node's built-in test runner and mock browser networking.

Extension checks use Node's built-in test runner and mocked VS Code APIs:

```powershell
cd vscode-extension
node --check extension.js
node --check extension-core.js
node --test extension.test.js
```

## Known limitations

- The workflow reports selected command output only; GitHub's complete job logs are not fetched.
- Provider progress is shown after the backend returns its actual attempts; no fake live provider state is displayed.
- Temporary result and duplicate protection are process-local, not shared across workers or restarts.
- Secret redaction is best effort. Review what your CI commands print and avoid deliberately echoing credentials.
