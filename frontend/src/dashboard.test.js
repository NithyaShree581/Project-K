import test from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'
import { createServer } from 'vite'
import { readFile } from 'node:fs/promises'

async function withApp(callback) {
  const server = await createServer({ server: { middlewareMode: true }, appType: 'custom' })
  try {
    const { default: App } = await server.ssrLoadModule('/src/App.jsx')
    return callback(App)
  } finally {
    await server.close()
  }
}

test('dashboard requires a per-user token before showing private workspace content', async () => {
  await withApp((App) => {
    const markup = renderToString(createElement(App))
    assert.match(markup, /Sign in to Project K/)
    assert.match(markup, /User token/)
    assert.doesNotMatch(markup, /Inspect a pipeline log/)
    assert.doesNotMatch(markup, /Recent manual analyses/)
  })
})

test('dashboard does not poll or expose private workflow result listings', async () => {
  const appSource = await readFile(new URL('./App.jsx', import.meta.url), 'utf8')
  const apiSource = await readFile(new URL('./services/api.js', import.meta.url), 'utf8')
  assert.match(appSource, /dashboard does not have GitHub repository authorization/)
  assert.doesNotMatch(appSource, /getRecentGitHubFailures/)
  assert.doesNotMatch(apiSource, /getRecentGitHubFailures/)
})

test('analysis result component displays returned provider and GitHub metadata', async () => {
  const server = await createServer({ server: { middlewareMode: true }, appType: 'custom' })
  try {
    const { default: AnalysisResults } = await server.ssrLoadModule('/src/components/AnalysisResults.jsx')
    const markup = renderToString(createElement(AnalysisResults, { item: {
      failure_id: 'failure-123', source: 'github_actions',
      metadata: { repository: 'owner/repo', workflow_name: 'CI', branch: 'main', run_number: 9,
        job_name: 'test', workflow_run_id: '99', workflow_url: 'https://github.com/owner/repo/actions/runs/99' },
      analysis: { analysis_completed: true, failure_category: 'Test Failure', detected_error: 'assertion failed',
        likely_root_cause: 'Expected output differed.', suggested_solution: ['Update the expectation.'],
        confidence: 0.82, analysis_source: 'ai', provider: 'gemini', model: 'gemini-flash', attempts: [], matched_lines: [] },
    } }))
    assert.match(markup, /Test Failure/)
    assert.match(markup, /gemini-flash/)
    assert.match(markup, /Update the expectation/)
    assert.match(markup, /Open failed run in GitHub/)
  } finally {
    await server.close()
  }
})
