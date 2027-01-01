const TOKEN_SECRET_KEY = 'projectK.backendToken'
const COMMANDS = {
  current: 'projectK.analyzeCurrentFile',
  selection: 'projectK.analyzeSelection',
  paste: 'projectK.pasteLog',
  setToken: 'projectK.setBackendToken',
  clearToken: 'projectK.clearBackendToken',
}

class ProjectKError extends Error {
  constructor(code, message) {
    super(message)
    this.name = 'ProjectKError'
    this.code = code
  }
}

function normalizeBackendUrl(value) {
  let url
  try {
    url = new URL(String(value || ''))
  } catch {
    throw new ProjectKError('invalid_url', 'Project K: Set a valid backend URL in the Project K settings.')
  }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new ProjectKError('invalid_url', 'Project K: Set a valid backend URL without credentials or query parameters.')
  }
  const host = url.hostname.toLowerCase().replace(/^\[|\]$/g, '')
  const isLoopback = host === 'localhost' || host.endsWith('.localhost') || host === '127.0.0.1' || host === '::1'
  if (url.protocol !== 'https:' && !isLoopback) {
    throw new ProjectKError('insecure_remote', 'Project K: Remote backends must use HTTPS before logs or authentication tokens can be sent.')
  }
  return url.toString().replace(/\/$/, '')
}

function makeFriendlyError(status) {
  if (status === 401 || status === 403) {
    return new ProjectKError('authentication', 'Project K: Backend authentication needs attention. Update or clear the stored backend token.')
  }
  if (status === 413) return new ProjectKError('too_large', 'Project K: The log exceeds the backend upload size limit.')
  if (status === 400) return new ProjectKError('invalid_log', 'Project K: The backend rejected this log. Check that it is a nonempty UTF-8 .txt or .log file.')
  if (status === 408 || status === 504) return new ProjectKError('timeout', 'Project K: The analysis request timed out. Try again or use a smaller log.')
  if (status === 503) return new ProjectKError('backend_unavailable', 'Project K: Unable to connect to the analysis backend.')
  return new ProjectKError('request_failed', 'Project K: The backend could not complete the analysis request.')
}

async function fetchWithTimeout(fetchImpl, url, options, timeoutMs) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    return await fetchImpl(url, { ...options, signal: controller.signal })
  } catch (error) {
    if (error?.name === 'AbortError') throw new ProjectKError('timeout', 'Project K: The analysis request timed out. Try again or use a smaller log.')
    throw new ProjectKError('backend_unavailable', 'Project K: Unable to connect to the analysis backend.')
  } finally {
    clearTimeout(timer)
  }
}

async function readJson(response) {
  try {
    return await response.json()
  } catch {
    throw new ProjectKError('invalid_response', 'Project K: The backend returned an unreadable response.')
  }
}

async function runAnalysis({ text, filename, backendUrl, token, fetchImpl = fetch, maxSizeMb = 5,
  uploadTimeoutMs = 60000, analysisTimeoutMs = 180000 }) {
  if (typeof text !== 'string' || !text.trim()) {
    throw new ProjectKError('invalid_log', 'Project K: Choose a nonempty log to analyze.')
  }
  const base = normalizeBackendUrl(backendUrl)
  if (!/\.(txt|log)$/i.test(filename)) filename += '.log'
  if (Buffer.byteLength(text, 'utf8') > Number(maxSizeMb) * 1024 * 1024) {
    throw new ProjectKError('too_large', `Project K: The log exceeds the configured ${Number(maxSizeMb)} MB limit.`)
  }
  const headers = token ? { Authorization: `Bearer ${token}` } : {}
  const body = new FormData()
  body.append('file', new Blob([text], { type: 'text/plain' }), filename)
  const uploadResponse = await fetchWithTimeout(fetchImpl, `${base}/api/logs/upload`, {
    method: 'POST', headers, body,
  }, uploadTimeoutMs)
  if (!uploadResponse.ok) throw makeFriendlyError(uploadResponse.status)
  const upload = await readJson(uploadResponse)
  if (typeof upload?.failure_id !== 'string' || !upload.failure_id) {
    throw new ProjectKError('invalid_response', 'Project K: The backend did not return a valid failure ID.')
  }
  const analysisResponse = await fetchWithTimeout(fetchImpl,
    `${base}/api/logs/${encodeURIComponent(upload.failure_id)}/analyze`, {
      method: 'POST', headers,
    }, analysisTimeoutMs)
  if (!analysisResponse.ok) throw makeFriendlyError(analysisResponse.status)
  const result = await readJson(analysisResponse)
  if (!result?.analysis || typeof result.analysis !== 'object') {
    throw new ProjectKError('invalid_response', 'Project K: The backend did not return a structured analysis.')
  }
  return result
}

function markdownEscape(value) {
  return String(value).replace(/[\\`*_{}[\]()<>#+.!|]/g, '\\$&')
}

function renderAnalysis(result) {
  const a = result.analysis
  const lines = ['# Project K Pipeline Analysis', '']
  const fields = [
    ['Failure category', a.failure_category],
    ['Detected error', a.detected_error],
    ['Likely root cause', a.likely_root_cause],
  ]
  if (result.failure_id) fields.unshift(['Failure ID', result.failure_id])
  for (const [label, value] of fields) {
    if (value !== undefined && value !== null && String(value).trim()) lines.push(`**${label}:** ${String(value).trim()}`, '')
  }
  const evidence = Array.isArray(a.matched_lines) ? a.matched_lines.filter(line => typeof line === 'string' && line.trim()) : []
  if (evidence.length) lines.push('## Relevant log evidence', '', ...evidence.map(line => `- \`${String(line).replace(/`/g, '\\`')}\``), '')
  const suggestions = Array.isArray(a.suggested_solution) ? a.suggested_solution : []
  if (suggestions.length) lines.push('## Suggested fix', '', ...suggestions.filter(x => typeof x === 'string' && x.trim()).map(x => `- ${x.trim()}`), '')
  if (typeof a.confidence === 'number' && Number.isFinite(a.confidence)) {
    lines.push(`**Confidence:** ${Math.round(Math.max(0, Math.min(1, a.confidence)) * 100)}%`, '')
  }
  const providerInfo = [a.provider, a.model].filter(value => typeof value === 'string' && value.trim())
  if (providerInfo.length) lines.push(`**Provider:** ${providerInfo.map(markdownEscape).join(' · ')}`, '')
  else if (a.analysis_source === 'rules') lines.push('**Analysis method:** Rule based', '')
  return lines.join('\n').trimEnd()
}

function createProjectKExtension(vscode, fetchImpl = fetch) {
  const results = vscode.window.createOutputChannel('Project K Analysis')
  const recentNotifications = new Map()

  function notifyOnce(kind, message, action) {
    const key = `${kind}:${message}`
    const now = Date.now()
    if (now - (recentNotifications.get(key) || 0) < 4000) return
    recentNotifications.set(key, now)
    if (recentNotifications.size > 20) recentNotifications.clear()
    const show = vscode.window[kind]
    const pending = show.call(vscode.window, message, ...(action ? [action] : []))
    if (action && pending?.then) pending.then(selected => { if (selected === action) results.show() })
  }

  async function analyzeText(context, text, filename) {
    const settings = vscode.workspace.getConfiguration('projectK')
    const backendUrl = settings.get('apiUrl', 'http://127.0.0.1:8000')
    const maxSizeMb = settings.get('maxLogSizeMb', 5)
    try {
      const token = await context.secrets.get(TOKEN_SECRET_KEY)
      const result = await vscode.window.withProgress({
        location: vscode.ProgressLocation.Notification,
        title: 'Project K is analyzing the log…',
        cancellable: false,
      }, () => runAnalysis({ text, filename, backendUrl, token, fetchImpl, maxSizeMb }))
      results.appendLine(renderAnalysis(result))
      results.appendLine('\n---\n')
      results.show(true)
      const completed = result.analysis.analysis_completed !== false
      const noFailure = String(result.analysis.failure_category || '').toLowerCase() === 'no failure'
      if (!completed) {
        notifyOnce('showWarningMessage', 'Project K: Analysis completed with warnings. View results.', 'View Results')
      } else if (noFailure) {
        notifyOnce('showInformationMessage', 'Project K: Pipeline analysis completed.', 'View Results')
      } else {
        notifyOnce('showInformationMessage', 'Project K: Pipeline failure analysed. View results.', 'View Results')
      }
    } catch (error) {
      const kind = error instanceof ProjectKError ? error.code : 'backend_unavailable'
      const message = error instanceof ProjectKError ? error.message : 'Project K: Unable to connect to the analysis backend.'
      notifyOnce(kind === 'invalid_log' || kind === 'too_large' ? 'showWarningMessage' : 'showErrorMessage', message)
    }
  }

  async function setToken(context) {
    const value = await vscode.window.showInputBox({
      prompt: 'Backend token for the configured Project K server (stored in VS Code SecretStorage)',
      password: true,
      ignoreFocusOut: true,
    })
    if (value === undefined) return
    if (!value.trim()) {
      notifyOnce('showWarningMessage', 'Project K: Enter a nonempty backend token, or run Clear Backend Token.')
      return
    }
    await context.secrets.store(TOKEN_SECRET_KEY, value.trim())
    notifyOnce('showInformationMessage', 'Project K: Backend token saved securely in VS Code.')
  }

  async function clearToken(context) {
    await context.secrets.delete(TOKEN_SECRET_KEY)
    notifyOnce('showInformationMessage', 'Project K: Stored backend token cleared.')
  }

  function activate(context) {
    context.subscriptions.push(results)
    context.subscriptions.push(
      vscode.commands.registerCommand(COMMANDS.current, async () => {
        const editor = vscode.window.activeTextEditor
        if (!editor) return notifyOnce('showWarningMessage', 'Project K: Open a log file first.')
        await analyzeText(context, editor.document.getText(), editor.document.fileName.split(/[\\/]/).pop() || 'pipeline.log')
      }),
      vscode.commands.registerCommand(COMMANDS.selection, async () => {
        const editor = vscode.window.activeTextEditor
        const text = editor?.document.getText(editor.selection)
        if (!text?.trim()) return notifyOnce('showWarningMessage', 'Project K: Select log text to analyze.')
        await analyzeText(context, text, 'selected-log.txt')
      }),
      vscode.commands.registerCommand(COMMANDS.paste, () => showPastePanel(vscode, analyzeText, context)),
      vscode.commands.registerCommand(COMMANDS.setToken, () => setToken(context)),
      vscode.commands.registerCommand(COMMANDS.clearToken, () => clearToken(context)),
    )
  }
  return { activate, analyzeText, results }
}

function showPastePanel(vscode, analyzeText, context) {
  const panel = vscode.window.createWebviewPanel('projectKPaste', 'Paste Pipeline Log', vscode.ViewColumn.Beside, { enableScripts: true })
  panel.webview.html = `<!doctype html><html><meta charset="utf-8"><style>body{font:14px var(--vscode-font-family);padding:16px}textarea{box-sizing:border-box;width:100%;height:65vh;background:var(--vscode-input-background);color:var(--vscode-input-foreground);border:1px solid var(--vscode-input-border);padding:10px}button{margin-top:12px;padding:8px 14px}</style><h2>Paste pipeline log</h2><textarea id="log" placeholder="Paste CI/CD output here"></textarea><br><button id="send">Analyze log</button><script>const vscode=acquireVsCodeApi();document.getElementById('send').onclick=()=>vscode.postMessage({text:document.getElementById('log').value})</script></html>`
  panel.webview.onDidReceiveMessage(async message => {
    if (typeof message.text !== 'string' || !message.text.trim()) return vscode.window.showWarningMessage('Project K: Paste a nonempty log.')
    await analyzeText(context, message.text, 'pasted-log.txt')
  })
}

module.exports = { COMMANDS, TOKEN_SECRET_KEY, ProjectKError, normalizeBackendUrl, runAnalysis, renderAnalysis, createProjectKExtension }
