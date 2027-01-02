import test from 'node:test'
import assert from 'node:assert/strict'
import { analyzeFile, ApiError, authenticateSession, getHealth, secureUploadTransportError, validateLogFile } from './api.js'
import { safeWorkflowUrl } from './github.js'

test('validates file type, emptiness and configured size limit', () => {
  assert.equal(validateLogFile({ name: 'pipeline.log', size: 20 }, 1), '')
  assert.match(validateLogFile({ name: 'pipeline.exe', size: 20 }, 1), /Only \.txt and \.log/)
  assert.match(validateLogFile({ name: 'empty.txt', size: 0 }, 1), /empty/)
  assert.match(validateLogFile({ name: 'large.txt', size: 2 * 1024 * 1024 }, 1), /1 MB/)
})

test('analyzes an uploaded file through both existing API endpoints and reports progress', async () => {
  const originals = { xhr: globalThis.XMLHttpRequest, form: globalThis.FormData, fetch: globalThis.fetch }
  const progress = []
  class FormDataMock { append() {} }
  class XHRMock {
    constructor() { this.upload = {}; this.status = 200 }
    open(method, url) { this.method = method; this.url = url }
    setRequestHeader(name, value) { this.headers = { ...(this.headers || {}), [name]: value } }
    send() {
      this.upload.onprogress({ lengthComputable: true, loaded: 100, total: 100 })
      this.responseText = JSON.stringify({ failure_id: 'failure-1' })
      this.onload()
    }
  }
  globalThis.FormData = FormDataMock
  globalThis.XMLHttpRequest = XHRMock
  globalThis.fetch = async (url, options) => {
    assert.equal(url, 'http://127.0.0.1:8000/api/logs/failure-1/analyze')
    assert.equal(options.method, 'POST')
    assert.equal(options.headers.Authorization, 'Bearer alice-token')
    return new Response(JSON.stringify({ failure_id: 'failure-1', analysis: { analysis_completed: true, failure_category: 'Test Failure' } }), { status: 200 })
  }
  try {
    const result = await analyzeFile({ name: 'ci.log', size: 25 }, { token: 'alice-token', onUploadProgress: (value) => progress.push(value) })
    assert.equal(result.analysis.failure_category, 'Test Failure')
    assert.equal(result.filename, 'ci.log')
    assert.deepEqual(progress, [100])
  } finally {
    globalThis.XMLHttpRequest = originals.xhr
    globalThis.FormData = originals.form
    globalThis.fetch = originals.fetch
  }
})

test('dashboard session authentication sends an individual bearer token securely', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async (url, options) => {
    assert.equal(url, 'http://127.0.0.1:8000/api/auth/session')
    assert.equal(options.headers.Authorization, 'Bearer personal-user-token')
    return new Response(JSON.stringify({ user_id: 'alice' }), { status: 200 })
  }
  try {
    assert.deepEqual(await authenticateSession('personal-user-token'), { user_id: 'alice' })
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('invalid upload is rejected before network calls', async () => {
  await assert.rejects(() => analyzeFile({ name: 'bad.exe', size: 12 }), (error) => error instanceof ApiError && error.code === 'invalid_file')
})

test('blocks sensitive log uploads to remote HTTP backends', () => {
  assert.match(secureUploadTransportError('', 'http://project-k.example/'), /require HTTPS/)
  assert.equal(secureUploadTransportError('http://127.0.0.1:8000', 'http://localhost:5173/'), '')
  assert.equal(secureUploadTransportError('https://api.example.test', 'https://dashboard.example.test/'), '')
})

test('backend errors preserve useful status and authentication details', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Provider temporarily unavailable.' }), { status: 503 })
  try {
    await assert.rejects(() => getHealth(), (error) => error instanceof ApiError && error.status === 503 && error.message.includes('Provider temporarily'))
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('workflow links are built only from validated repository and run metadata', () => {
  assert.equal(safeWorkflowUrl({ repository: 'NithyaShree581/Project-K', workflow_run_id: '12345' }), 'https://github.com/NithyaShree581/Project-K/actions/runs/12345')
  assert.equal(safeWorkflowUrl({ repository: 'evil.example/path', workflow_run_id: '12345' }), null)
  assert.equal(safeWorkflowUrl({ repository: 'owner/repo', workflow_run_id: '12345?redirect=evil' }), null)
})
