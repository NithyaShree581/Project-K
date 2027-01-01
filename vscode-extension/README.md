# Project K VS Code extension

Open the folder in VS Code and use **Project K: Analyze Current File**, **Project K: Analyze Selected Text**, or **Project K: Paste and Analyze Log** from the Command Palette. The editor selection command is also available from the context menu. Set `projectK.apiUrl` to the backend base URL; use HTTPS for remote deployments. It submits logs only to Project K's existing FastAPI endpoints and displays the returned analysis in a Markdown document.

The extension is dependency-free JavaScript. To install locally, open this directory in VS Code and run **Developer: Install Extension from Location...** (or package it with `vsce` if available).
