import { useCallback, useEffect, useMemo, useState } from 'react'
import './App.css'
import AnalysisResults from './components/AnalysisResults'
import LogUpload from './components/LogUpload'
import ProviderStatus from './components/ProviderStatus'
import RecentActivity from './components/RecentActivity'
import { safeWorkflowUrl } from './services/github'
import StatusBadge from './components/StatusBadge'
import { analyzeFile, getHealth, getRecentGitHubFailures } from './services/api'

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: '◫' },
  { id: 'github', label: 'GitHub Actions', icon: '⌘' },
  { id: 'session', label: 'Session activity', icon: '◷' },
]

function MetricCard({ label, value, note, tone = '' }) {
  return <article className={`metric-card ${tone}`}><span>{label}</span><strong>{value}</strong><small>{note}</small></article>
}

function DashboardOverview({ items, health, busy, onSelect }) {
  const completed = items.filter((item) => item.analysis?.analysis_completed).length
  const failed = items.length - completed
  const categories = items.reduce((counts, item) => {
    const category = item.analysis?.failure_category
    if (category) counts[category] = (counts[category] || 0) + 1
    return counts
  }, {})
  const commonCategory = Object.entries(categories).sort((a, b) => b[1] - a[1])[0]
  return <>
    <div className="page-title-row"><div><p className="eyebrow">ENGINEERING / OVERVIEW</p><h1>Pipeline intelligence</h1><p className="page-subtitle">Understand failed builds and get to a practical fix sooner.</p></div><span className="session-tag"><i /> Temporary memory only</span></div>
    <div className="metrics-grid">
      <MetricCard label="Recent analyses in memory" value={items.length} note="Browser activity plus temporary GitHub results" />
      <MetricCard label="Completed" value={completed} note="Backend returned a completed result" tone="metric-green" />
      <MetricCard label="Needs attention" value={failed} note="Incomplete or unavailable analysis" tone="metric-amber" />
      <MetricCard label="Most common category" value={commonCategory?.[0] || '—'} note={commonCategory ? `${commonCategory[1]} in this session` : 'No category data yet'} tone="metric-violet" />
    </div>
    <div className="overview-grid">
      <div className="overview-upload"><LogUpload maxSizeMb={health?.max_upload_size_mb || 5} busy={busy} onAnalyze={onSelect} /></div>
      <section className="panel workflow-panel"><div className="panel-heading"><div><p className="eyebrow">AUTOMATION</p><h2>Failure to fix</h2></div><span className="panel-icon">↗</span></div><div className="flow-list"><div><b>01</b><span><strong>Pipeline runs</strong><small>GitHub Actions executes build and test steps.</small></span></div><div><b>02</b><span><strong>Failure output is captured</strong><small>The workflow submits selected command output securely.</small></span></div><div><b>03</b><span><strong>Project K diagnoses it</strong><small>Rules run first, with AI failover for harder cases.</small></span></div><div><b>04</b><span><strong>Review the result</strong><small>Open the failed run or inspect the suggested fix here.</small></span></div></div><a className="text-link" href="https://github.com/NithyaShree581/Project-K/actions" target="_blank" rel="noreferrer">View repository workflows <span>↗</span></a></section>
    </div>
    <section className="panel recent-panel"><div className="panel-heading"><div><p className="eyebrow">LIVE SESSION</p><h2>Recent analysis</h2></div><button className="text-button" onClick={() => window.dispatchEvent(new CustomEvent('project-k-nav', { detail: 'session' }))}>View all <span>→</span></button></div><RecentActivity items={items} onSelect={onSelect} /></section>
  </>
}

function GitHubPage({ items, onSelect, error }) {
  return <>
    <div className="page-title-row"><div><p className="eyebrow">INTEGRATIONS / GITHUB ACTIONS</p><h1>Workflow failures</h1><p className="page-subtitle">Failure context received from configured Project K CI workflows.</p></div><StatusBadge tone="neutral">Temporary backend memory</StatusBadge></div>
    {error && <div className="notice notice-error" role="status">Could not refresh GitHub failures: {error}</div>}
    {!items.length ? <div className="panel empty-state github-empty"><span className="empty-icon">⌘</span><h2>No GitHub failures received</h2><p>When a configured workflow fails, it sends captured build or test output to the protected ingestion endpoint. No workflow history is fabricated or stored permanently.</p><a href="https://github.com/NithyaShree581/Project-K/actions" target="_blank" rel="noreferrer" className="button-secondary">Open GitHub Actions ↗</a></div> : <div className="github-run-list">{items.map((item) => {
      const meta = item.metadata || {}
      const link = safeWorkflowUrl(meta)
      return <article className="panel github-run" key={item.failure_id}>
        <div className="run-top"><span className="repo-mark">⌘</span><div className="run-heading"><strong>{meta.repository || 'Repository unavailable'}</strong><small>{meta.workflow_name || 'Workflow'} · {meta.job_name || 'Job'}</small></div><StatusBadge tone={item.analysis?.analysis_completed ? 'success' : 'warning'}>{item.analysis?.analysis_completed ? 'Analyzed' : 'Analysis incomplete'}</StatusBadge></div>
        <div className="run-facts"><div><span>Branch</span><strong>{meta.branch || '—'}</strong></div><div><span>Run</span><strong>#{meta.run_number || meta.workflow_run_id || '—'}</strong></div><div><span>Commit</span><strong className="commit-sha">{meta.commit_sha?.slice(0, 12) || '—'}</strong></div><div><span>Category</span><strong>{item.analysis?.failure_category || '—'}</strong></div></div>
        <p className="run-cause">{item.analysis?.likely_root_cause || 'No root cause was returned.'}</p>
        <div className="run-bottom"><span>Provider: {item.analysis?.provider ? `${item.analysis.provider} · ${item.analysis.model}` : item.analysis?.analysis_source || 'not returned'}</span><div><button className="text-button" onClick={() => onSelect(item)}>View analysis →</button>{link && <a className="text-link" href={link} target="_blank" rel="noreferrer">Open run ↗</a>}</div></div>
      </article>
    })}</div>}
  </>
}

function SessionPage({ items, onSelect }) {
  return <><div className="page-title-row"><div><p className="eyebrow">SESSION / ACTIVITY</p><h1>Recent analysis activity</h1><p className="page-subtitle">Manual results live in browser memory; GitHub summaries expire from backend memory.</p></div><StatusBadge tone="neutral">{items.length} {items.length === 1 ? 'result' : 'results'}</StatusBadge></div><section className="panel session-panel"><RecentActivity items={items} onSelect={onSelect} /></section></>
}

function App() {
  const [page, setPage] = useState('overview')
  const [health, setHealth] = useState(null)
  const [healthLoading, setHealthLoading] = useState(true)
  const [items, setItems] = useState([])
  const [selected, setSelected] = useState(null)
  const [busy, setBusy] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [notice, setNotice] = useState('')
  const [githubError, setGithubError] = useState('')

  const refreshHealth = useCallback(async () => {
    try { setHealth(await getHealth()) } catch { setHealth(null) } finally { setHealthLoading(false) }
  }, [])

  const refreshGitHub = useCallback(async () => {
    try {
      const response = await getRecentGitHubFailures()
      const githubItems = (response.items || []).map((item) => ({ ...item, source: 'github_actions' }))
      setItems((current) => {
        const manualItems = current.filter((item) => item.source !== 'github_actions')
        const byId = new Map(current.filter((item) => item.source === 'github_actions').map((item) => [item.failure_id, item]))
        githubItems.forEach((item) => byId.set(item.failure_id, item))
        return [...manualItems, ...byId.values()].sort((a, b) => (b.receivedAt || b.metadata?.timestamp || '').localeCompare(a.receivedAt || a.metadata?.timestamp || '')).slice(0, 50)
      })
      setGithubError('')
    } catch (error) { setGithubError(error.message) }
  }, [])

  useEffect(() => {
    refreshHealth()
    const timer = window.setInterval(refreshHealth, 30000)
    return () => window.clearInterval(timer)
  }, [refreshHealth])

  useEffect(() => {
    refreshGitHub()
    const timer = window.setInterval(refreshGitHub, 20000)
    return () => window.clearInterval(timer)
  }, [refreshGitHub])

  useEffect(() => {
    const navigate = (event) => setPage(event.detail)
    window.addEventListener('project-k-nav', navigate)
    return () => window.removeEventListener('project-k-nav', navigate)
  }, [])

  const githubItems = useMemo(() => items.filter((item) => item.source === 'github_actions'), [items])
  const selectedItem = selected === false ? null : selected || items[0] || null

  const handleAnalyze = async (file) => {
    setBusy(true)
    setUploadProgress(0)
    setNotice('Uploading the selected log…')
    setSelected(false)
    try {
      const result = await analyzeFile(file, {
        maxSizeMb: health?.max_upload_size_mb || 5,
        onUploadProgress: setUploadProgress,
        onUploaded: () => { setUploadProgress(0); setNotice('Log uploaded. Waiting for backend analysis…') },
      })
      const item = { ...result, receivedAt: new Date().toISOString() }
      setItems((current) => [item, ...current.filter((existing) => existing.failure_id !== item.failure_id)].slice(0, 50))
      setSelected(item)
      setPage('overview')
      setNotice(result.analysis?.analysis_completed ? 'Analysis returned by the backend.' : 'Rules ran; AI providers were unavailable or returned no usable result.')
    } catch (error) {
      setNotice(error.message)
    } finally {
      setBusy(false)
      setUploadProgress(0)
    }
  }

  const chooseItem = (item) => {
    setSelected(item)
    setPage('overview')
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#overview" onClick={() => setPage('overview')}>
        <span className="brand-mark">K<span>.</span></span><span className="brand-copy"><strong>Project K</strong><small>Pipeline intelligence</small></span>
      </a>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="main-nav" aria-label="Main navigation">{NAV_ITEMS.map((item) => <button key={item.id} className={`nav-link ${page === item.id ? 'active' : ''}`} onClick={() => setPage(item.id)}><span>{item.icon}</span>{item.label}{item.id === 'github' && githubItems.length > 0 && <b>{githubItems.length}</b>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="sidebar-note"><span className={`backend-light ${health ? 'online' : ''}`} /><div><strong>{health ? 'API connected' : healthLoading ? 'Connecting…' : 'API offline'}</strong><small>FastAPI · local service</small></div></div><p className="sidebar-footnote">Analysis is temporary.<br />No permanent result history.</p></div>
    </aside>
    <main className="main-content">
      <header className="topbar"><div className="breadcrumb"><span>PROJECT K</span><i>/</i><strong>{NAV_ITEMS.find((item) => item.id === page)?.label}</strong></div><div className="topbar-right"><span className="private-label"><i /> Session workspace</span><span className="avatar">K</span></div></header>
      <div className="content-wrap">
        <ProviderStatus health={health} loading={healthLoading} />
        {notice && page === 'overview' && <div className={`notice ${notice.startsWith('Analysis returned') ? 'notice-success' : notice.startsWith('Rules ran') ? 'notice-warning' : 'notice-info'}`} role="status">{busy && <span className="spinner" />}{notice}{busy && uploadProgress > 0 && <span className="progress-value">{uploadProgress}% uploaded</span>}{!busy && <button aria-label="Dismiss status" onClick={() => setNotice('')}>×</button>}</div>}
        {page === 'overview' && <>
          <DashboardOverview items={items} health={health} busy={busy} onSelect={handleAnalyze} />
          {busy && <div className="panel analyzing-state"><span className="spinner large" /><div><strong>{uploadProgress > 0 ? `Uploading log · ${uploadProgress}%` : 'Waiting for backend analysis'}</strong><p>Project K is processing the request. Provider details appear only when returned by FastAPI.</p></div></div>}
          {selectedItem && !busy && <AnalysisResults item={selectedItem} />}
        </>}
        {page === 'github' && <GitHubPage items={githubItems} onSelect={chooseItem} error={githubError} />}
        {page === 'session' && <SessionPage items={items} onSelect={chooseItem} />}
      <footer className="app-footer"><span>Project K · CI/CD failure analyzer</span><span>Browser activity is temporary; GitHub summaries expire from backend memory.</span></footer>
      </div>
    </main>
  </div>
}

export default App
