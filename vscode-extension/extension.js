const vscode = require('vscode')

function activate(context) {
  context.subscriptions.push(
    vscode.commands.registerCommand('projectK.analyzeCurrentFile', async () => {
      const editor = vscode.window.activeTextEditor
      if (!editor) return vscode.window.showWarningMessage('Open a log file first.')
      await analyzeText(editor.document.getText(), editor.document.fileName.split(/[\\/]/).pop() || 'pipeline.log')
    }),
    vscode.commands.registerCommand('projectK.analyzeSelection', async () => {
      const editor = vscode.window.activeTextEditor
      const text = editor?.document.getText(editor.selection)
      if (!text) return vscode.window.showWarningMessage('Select the log lines to analyze.')
      await analyzeText(text, 'selected-log.txt')
    }),
    vscode.commands.registerCommand('projectK.pasteLog', showPastePanel),
  )
}

function showPastePanel() {
  const panel = vscode.window.createWebviewPanel('projectKPaste', 'Paste Pipeline Log', vscode.ViewColumn.Beside, { enableScripts: true })
  panel.webview.html = `<!doctype html><html><meta charset="utf-8"><style>body{font:14px var(--vscode-font-family);padding:16px}textarea{box-sizing:border-box;width:100%;height:65vh;background:var(--vscode-input-background);color:var(--vscode-input-foreground);border:1px solid var(--vscode-input-border);padding:10px}button{margin-top:12px;padding:8px 14px}</style><h2>Paste pipeline log</h2><textarea id="log" placeholder="Paste CI/CD output here"></textarea><br><button id="send">Analyze log</button><script>const vscode=acquireVsCodeApi();document.getElementById('send').onclick=()=>vscode.postMessage({text:document.getElementById('log').value})</script></html>`
  panel.webview.onDidReceiveMessage(async message => {
    if (typeof message.text !== 'string' || !message.text.trim()) return vscode.window.showWarningMessage('Paste a nonempty log.')
    await analyzeText(message.text, 'pasted-log.txt')
  })
}

async function analyzeText(text, filename) {
  const config = vscode.workspace.getConfiguration('projectK')
  const base = String(config.get('apiUrl', 'http://127.0.0.1:8000')).replace(/\/$/, '')
  const max = Number(config.get('maxLogSizeMb', 5)) * 1024 * 1024
  if (!/\.([^.]+)$/.test(filename)) filename += '.log'
  if (!/\.(txt|log)$/i.test(filename)) filename += '.log'
  if (Buffer.byteLength(text, 'utf8') > max) return vscode.window.showErrorMessage(`Log exceeds the configured ${config.get('maxLogSizeMb', 5)} MB limit.`)
  await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: 'Project K is analyzing the log…', cancellable: false }, async () => {
    try {
      const body = new FormData()
      body.append('file', new Blob([text], { type: 'text/plain' }), filename)
      const uploadResponse = await fetch(`${base}/api/logs/upload`, { method: 'POST', body })
      const upload = await uploadResponse.json()
      if (!uploadResponse.ok) throw new Error(upload.detail || `Upload failed (${uploadResponse.status}).`)
      const response = await fetch(`${base}/api/logs/${encodeURIComponent(upload.failure_id)}/analyze`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || `Analysis failed (${response.status}).`)
      const a = result.analysis || {}
      const report = `# Project K Analysis\n\n- **Failure ID:** ${result.failure_id}\n- **Category:** ${a.failure_category || 'Unknown'}\n- **Confidence:** ${a.confidence ?? 'Unknown'}\n- **Provider:** ${a.provider || 'Rules engine'}\n\n## Detected error\n\n${a.detected_error || 'No error details returned.'}\n\n## Likely root cause\n\n${a.likely_root_cause || 'No root cause returned.'}\n\n## Suggested solution\n\n${(a.suggested_solution || []).map(item => `- ${item}`).join('\\n') || 'No suggested fix returned.'}\n`
      const document = await vscode.workspace.openTextDocument({ language: 'markdown', content: report })
      await vscode.window.showTextDocument(document, vscode.ViewColumn.Beside)
    } catch (error) {
      vscode.window.showErrorMessage(`Project K: ${error.message}`)
    }
  })
}

function deactivate() {}
module.exports = { activate, deactivate }
