# Project K VS Code extension

Project K has a React dashboard and this VS Code extension. Both use the same FastAPI analysis backend. The dashboard displays results directly; the extension uses native VS Code notifications and keeps structured analysis in the **Project K Analysis** output channel.

## Commands

Use **Project K: Analyze Current Log File**, **Project K: Analyze Selected Text**, or **Project K: Analyze Pasted Log** from the Command Palette. Selected text is also available from the editor context menu. **Project K: Set Backend Token** stores a bearer token in VS Code SecretStorage. **Project K: Clear Backend Token** removes it. Tokens are never kept in extension settings or included in output. The extension does not store Gemini or Groq keys and never calls providers directly.

## Backend URL and transport

Set `projectK.apiUrl` in VS Code settings. For local development, use `http://127.0.0.1:8000` while running FastAPI locally. For remote use, configure an HTTPS backend URL. The current public HTTP dashboard is static only; NGINX rejects API calls there, and this extension refuses to send logs or tokens to any remote HTTP backend. A bearer token is sent only to an HTTPS backend. The backend validates the individual token from `PROJECT_K_USER_TOKENS_JSON` and scopes uploaded logs to that user. Do not use the GitHub Actions ingestion token as a person's credential. The extension does not retrieve automatic GitHub results.

## Run locally

Open this folder in VS Code and press **F5**. The included launch configuration starts an Extension Development Host. Set the backend URL in that host's settings, then open a `.txt` or `.log` file and run a command. Results remain available in **View → Output → Project K Analysis** after notifications disappear.

## Package and install

From this folder, package the extension as a VSIX and install it locally:

```powershell
npx --yes @vscode/vsce package
code --install-extension .\project-k-pipeline-analyzer-1.0.0.vsix
```

Packaging requires npm/npx and `@vscode/vsce`. The local verification environment used for this release had Node and VS Code but no npm/npx, so VSIX packaging could not be run there.

To install a shared VSIX, run `code --install-extension <path-to-vsix>` or use VS Code's **Install from VSIX...** command. This extension is not published on the VS Code Marketplace.
