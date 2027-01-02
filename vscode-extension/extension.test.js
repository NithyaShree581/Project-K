const test = require('node:test')
const assert = require('node:assert/strict')
const {
  COMMANDS,
  TOKEN_SECRET_KEY,
  ProjectKError,
  normalizeBackendUrl,
  renderAnalysis,
  runAnalysis,
  createProjectKExtension,
} = require('./extension-core')

function response(payload, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload }
}

const detailedAnalysis = {
  analysis_completed: true,
  analysis_source: 'ai',
  failure_category: 'Dependency Error',
  detected_error: 'ModuleNotFoundError',
  likely_root_cause: 'The package was not installed.',
  matched_lines: ['ERROR: ModuleNotFoundError: no module named acme'],
  suggested_solution: ['Add acme to requirements.txt.'],
  confidence: 0.92,
  provider: 'groq',
  model: 'openai/gpt-oss-20b',
}

function mockVscode({ apiUrl = 'http://127.0.0.1:8000', editor = { document: { fileName: 'ci.log', getText: () => 'ERROR: sample failure' }, selection: {} }, inputValue = undefined } = {}) {
  const commands = new Map()
  const notifications = []
  const output = { lines: [], shows: 0, appendLine(value) { this.lines.push(value) }, show() { this.shows++ }, dispose() {} }
  const secrets = new Map()
  const context = { subscriptions: [], secrets: {
    async get(key) { return secrets.get(key) },
    async store(key, value) { secrets.set(key, value) },
    async delete(key) { secrets.delete(key) },
  } }
  const window = {
    activeTextEditor: editor,
    createOutputChannel: () => output,
    showInformationMessage: (message, ...actions) => { notifications.push({ kind: 'info', message, actions }); return Promise.resolve(actions[0]) },
    showWarningMessage: (message, ...actions) => { notifications.push({ kind: 'warning', message, actions }); return Promise.resolve(actions[0]) },
    showErrorMessage: (message, ...actions) => { notifications.push({ kind: 'error', message, actions }); return Promise.resolve(actions[0]) },
    showInputBox: async () => inputValue,
    withProgress: async (_options, task) => task(),
    createWebviewPanel: () => ({ webview: { onDidReceiveMessage() {}, set html(_value) {} } }),
  }
  return {
    vscode: {
      window,
      ViewColumn: { Beside: 2 },
      ProgressLocation: { Notification: 1 },
      workspace: { getConfiguration: () => ({ get: (key, fallback) => key === 'apiUrl' ? apiUrl : fallback }) },
      commands: { registerCommand: (name, callback) => { commands.set(name, callback); return { dispose() {} } } },
    },
    context,
    commands,
    notifications,
    output,
    secrets,
  }
}

test('allows local HTTP and requires HTTPS for remote backends', () => {
  assert.equal(normalizeBackendUrl('http://127.0.0.1:8000/'), 'http://127.0.0.1:8000')
  assert.equal(normalizeBackendUrl('https://project-k.example/'), 'https://project-k.example')
  assert.throws(() => normalizeBackendUrl('http://project-k.example'), error => error.code === 'insecure_remote')
})

test('uploads and analyzes through the shared API with a SecretStorage token', async () => {
  const calls = []
  const result = await runAnalysis({ text: 'safe synthetic log', filename: 'ci.log', backendUrl: 'https://project-k.example', token: 'secret-token', fetchImpl: async (url, options) => {
    calls.push({ url, options })
    return calls.length === 1 ? response({ failure_id: 'failure-1' }) : response({ failure_id: 'failure-1', analysis: detailedAnalysis })
  } })
  assert.equal(result.analysis.provider, 'groq')
  assert.equal(calls.length, 2)
  assert.equal(calls[0].options.headers.Authorization, 'Bearer secret-token')
  assert.equal(calls[1].url, 'https://project-k.example/api/logs/failure-1/analyze')
})

test('maps invalid authentication to a clear but safe error', async () => {
  await assert.rejects(runAnalysis({ text: 'log', filename: 'ci.log', backendUrl: 'https://project-k.example', token: 'secret-token', fetchImpl: async () => response({ detail: 'secret-token' }, 401) }), error => error.code === 'authentication' && !error.message.includes('secret-token'))
})

test('maps network failure and request timeout without exposing headers', async () => {
  await assert.rejects(runAnalysis({ text: 'log', filename: 'ci.log', backendUrl: 'https://project-k.example', token: 'secret-token', fetchImpl: async () => { throw new Error('network details') } }), error => error.code === 'backend_unavailable' && !error.message.includes('secret-token'))
  const slowFetch = (_url, options) => new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => reject(Object.assign(new Error('abort'), { name: 'AbortError' }))))
  await assert.rejects(runAnalysis({ text: 'log', filename: 'ci.log', backendUrl: 'https://project-k.example', fetchImpl: slowFetch, uploadTimeoutMs: 5 }), error => error.code === 'timeout')
})

test('renders only returned analysis fields and includes evidence, fixes and provider', () => {
  const markdown = renderAnalysis({ failure_id: 'failure-1', analysis: detailedAnalysis })
  assert.match(markdown, /Dependency Error/)
  assert.match(markdown, /Relevant log evidence/)
  assert.match(markdown, /Add acme to requirements\.txt/)
  assert.match(markdown, /92%/)
  assert.match(markdown, /groq · openai\/gpt-oss-20b/)
  const sparse = renderAnalysis({ analysis: { analysis_completed: true, failure_category: 'Unknown' } })
  assert.doesNotMatch(sparse, /undefined|null|No summary returned/)
})

test('shows native success notification and opens persistent output on its action', async () => {
  const mock = mockVscode()
  const ext = createProjectKExtension(mock.vscode, async () => response({ failure_id: 'failure-2', analysis: detailedAnalysis }))
  ext.activate(mock.context)
  await mock.commands.get(COMMANDS.current)()
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(mock.notifications[0].kind, 'info')
  assert.equal(mock.notifications[0].message, 'Project K: Pipeline failure analysed. View results.')
  assert.equal(mock.notifications[0].actions[0], 'View Results')
  assert.match(mock.output.lines.join('\n'), /Likely root cause/)
  assert.equal(mock.output.shows, 2)
})

test('shows warning for partial analysis and error for unavailable backend', async () => {
  const sparseResult = { failure_id: 'failure-3', analysis: { analysis_completed: false, failure_category: 'Dependency Error' } }
  const partial = mockVscode()
  let count = 0
  const partialExt = createProjectKExtension(partial.vscode, async () => ++count === 1 ? response({ failure_id: 'failure-3' }) : response(sparseResult))
  partialExt.activate(partial.context)
  await partial.commands.get(COMMANDS.current)()
  assert.equal(partial.notifications.at(-1).kind, 'warning')

  const unavailable = mockVscode()
  createProjectKExtension(unavailable.vscode, async () => { throw new Error('private network detail') }).activate(unavailable.context)
  await unavailable.commands.get(COMMANDS.current)()
  assert.equal(unavailable.notifications[0].kind, 'error')
  assert.equal(unavailable.notifications[0].message, 'Project K: Unable to connect to the analysis backend.')

  const auth = mockVscode()
  auth.secrets.set(TOKEN_SECRET_KEY, 'secret-token')
  createProjectKExtension(auth.vscode, async () => response({ detail: 'secret-token' }, 401)).activate(auth.context)
  await auth.commands.get(COMMANDS.current)()
  assert.equal(auth.notifications[0].kind, 'error')
  assert.match(auth.notifications[0].message, /authentication needs attention/i)
  assert.equal(auth.notifications[0].message.includes('secret-token'), false)
})

test('stores and clears backend tokens only in SecretStorage', async () => {
  const mock = mockVscode({ inputValue: 'secret-token' })
  const extension = createProjectKExtension(mock.vscode, async () => response({ failure_id: 'failure-4' }, 401))
  extension.activate(mock.context)
  await mock.commands.get(COMMANDS.setToken)()
  assert.equal(mock.secrets.get(TOKEN_SECRET_KEY), 'secret-token')
  await mock.commands.get(COMMANDS.clearToken)()
  assert.equal(mock.secrets.has(TOKEN_SECRET_KEY), false)
  assert.equal(mock.notifications.some(item => item.message.includes('secret-token')), false)
})

test('uses a stored token for HTTPS requests without exposing it in results', async () => {
  const mock = mockVscode({ apiUrl: 'https://project-k.example' })
  mock.secrets.set(TOKEN_SECRET_KEY, 'secret-token')
  const headers = []
  const extension = createProjectKExtension(mock.vscode, async (_url, options) => {
    headers.push(options.headers)
    return headers.length === 1 ? response({ failure_id: 'failure-5' }) : response({ failure_id: 'failure-5', analysis: detailedAnalysis })
  })
  extension.activate(mock.context)
  await mock.commands.get(COMMANDS.current)()
  assert.equal(headers[0].Authorization, 'Bearer secret-token')
  assert.equal(mock.output.lines.join('\n').includes('secret-token'), false)
  assert.equal(mock.notifications.some(item => item.message.includes('secret-token')), false)
})

test('blocks logs and tokens from being sent to the current public HTTP backend', async () => {
  let called = false
  await assert.rejects(runAnalysis({ text: 'private log', filename: 'ci.log', backendUrl: 'http://project-k.example', token: 'secret-token', fetchImpl: async () => { called = true } }), error => error instanceof ProjectKError && error.code === 'insecure_remote')
  assert.equal(called, false)
})
