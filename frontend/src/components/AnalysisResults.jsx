import StatusBadge from './StatusBadge'
import { safeWorkflowUrl } from '../services/github'

function confidenceLabel(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return null
  return `${Math.round(Math.max(0, Math.min(1, value)) * 100)}%`
}

export default function AnalysisResults({ item }) {
  if (!item) return null
  const { analysis, failure_id: failureId, filename, metadata } = item
  const suggestions = Array.isArray(analysis.suggested_solution) ? analysis.suggested_solution : [analysis.suggested_solution].filter(Boolean)
  const confidence = confidenceLabel(analysis.confidence)
  const workflowUrl = safeWorkflowUrl(metadata)
  return (
    <section className="panel results-panel" id="results" aria-labelledby="results-heading">
      <div className="panel-heading result-heading">
        <div><p className="eyebrow">FAILURE {failureId?.slice(0, 8) || ''}</p><h2 id="results-heading">Analysis results</h2></div>
        <StatusBadge tone={analysis.analysis_completed ? 'success' : 'warning'}>{analysis.analysis_completed ? 'Analysis complete' : 'Partial analysis'}</StatusBadge>
      </div>
      <p className="result-file">{filename || (metadata ? `${metadata.repository} · ${metadata.workflow_name}` : 'Pipeline log')}</p>
      {metadata && <div className="workflow-context"><span>{metadata.branch}</span><span>run #{metadata.run_number}</span><span>{metadata.job_name}</span></div>}
      <div className="answer-grid">
        <article className="answer-card answer-error"><span className="answer-kicker">01 · WHAT FAILED?</span><h3>{analysis.failure_category || 'Unclassified failure'}</h3><code>{analysis.detected_error || 'No detected error was returned.'}</code></article>
        <article className="answer-card"><span className="answer-kicker">02 · WHY DID IT FAIL?</span><p>{analysis.likely_root_cause || 'The backend did not return a root cause.'}</p></article>
        <article className="answer-card answer-solution"><span className="answer-kicker">03 · HOW CAN IT BE FIXED?</span>
          {suggestions.length ? <ol>{suggestions.map((step, index) => <li key={`${index}-${step}`}>{step}</li>)}</ol> : <p>No suggested steps were returned.</p>}
        </article>
      </div>
      <div className="analysis-meta">
        <div><span>Method</span><strong>{analysis.analysis_source || 'Not provided'}</strong></div>
        {analysis.provider && <div><span>Provider / model</span><strong>{analysis.provider} · {analysis.model || 'model not returned'}</strong></div>}
        {confidence && <div><span>Confidence</span><strong>{confidence}</strong></div>}
      </div>
      {analysis.attempts?.length > 0 && <details className="attempts-detail"><summary>Provider attempts ({analysis.attempts.length})</summary><div className="attempt-list">{analysis.attempts.map((attempt, index) => <div className="attempt-row" key={`${attempt.provider}-${attempt.model}-${index}`}><span>{attempt.provider} · {attempt.model}</span><StatusBadge tone={attempt.outcome === 'success' ? 'success' : attempt.outcome === 'failed' ? 'danger' : 'neutral'}>{attempt.outcome}</StatusBadge>{attempt.error_type && <small>{attempt.error_type}</small>}{typeof attempt.latency_ms === 'number' && <small>{attempt.latency_ms} ms</small>}</div>)}</div></details>}
      <details className="matched-lines"><summary>Matched log lines ({analysis.matched_lines?.length || 0})</summary>{analysis.matched_lines?.length ? analysis.matched_lines.map((line, index) => <code key={index}>{line}</code>) : <p>No matching lines were returned.</p>}</details>
      {workflowUrl && <a className="run-link" href={workflowUrl} target="_blank" rel="noreferrer">Open failed run in GitHub <span aria-hidden="true">↗</span></a>}
    </section>
  )
}
