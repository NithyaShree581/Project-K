# Project K dashboard

The Vite/React dashboard supports manual `.txt` and `.log` uploads to the FastAPI backend. For local development, use `npm install` and `npm run dev`; the default backend is `http://127.0.0.1:8000`. Set `VITE_API_URL` before the build to select another API origin. Never put a credential in `VITE_API_URL`, because Vite embeds it in the public bundle.

Remote log uploads require HTTPS. The dashboard asks for an individual backend token configured in `PROJECT_K_USER_TOKENS_JSON`, keeps it in tab memory, and sends it as a bearer token. FastAPI scopes raw logs by that authenticated user. CORS is not authentication. Automatic workflow results stay in their originating GitHub Actions run summary because the app has no GitHub repository authorization integration.

Run `npm test` and `npm run build` for local checks. The GitHub Actions workflow installs dependencies with `npm ci`, then runs both commands.
