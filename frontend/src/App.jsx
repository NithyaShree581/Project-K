import { useCallback, useEffect, useState } from 'react'
import './App.css'
import AnalysisResults from './components/AnalysisResults'
import LogUpload from './components/LogUpload'
import ProviderStatus from './components/ProviderStatus'
import RecentActivity from './components/RecentActivity'
import StatusBadge from './components/StatusBadge'
import { analyzeFile, authenticateSession, getHealth } from './services/api'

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
      <MetricCard label="Recent manual analyses" value={items.length} note="This browser session only" />
      <MetricCard label="Completed" value={completed} note="Backend returned a completed result" tone="metric-green" />
      <MetricCard label="Needs attention" value={failed} note="Incomplete or unavailable analysis" tone="metric-amber" />
      <MetricCard label="Most common category" value={commonCategory?.[0] || '—'} note={commonCategory ? `${commonCategory[1]} in this session` : 'No category data yet'} tone="metric-violet" />
    </div>
    <div className="overview-grid">
      <div className="overview-upload"><LogUpload maxSizeMb={health?.max_upload_size_mb || 5} busy={busy} onAnalyze={onSelect} /></div>
      <section className="panel workflow-panel"><div className="panel-heading"><div><p className="eyebrow">AUTOMATION</p><h2>Failure to fix</h2></div><span className="panel-icon">↗</span></div><div className="flow-list"><div><b>01</b><span><strong>Pipeline runs</strong><small>GitHub Actions executes build and test steps.</small></span></div><div><b>02</b><span><strong>Failure output is captured</strong><small>The workflow sends a bounded, redacted excerpt over HTTPS.</small></span></div><div><b>03</b><span><strong>Project K diagnoses it</strong><small>Rules run first, with AI failover for harder cases.</small></span></div><div><b>04</b><span><strong>Review the result</strong><small>The structured analysis appears in that GitHub Actions run summary.</small></span></div></div><a className="text-link" href="https://github.com/NithyaShree581/Project-K/actions" target="_blank" rel="noreferrer">View repository workflows <span>↗</span></a></section>
    </div>
    <section className="panel recent-panel"><div className="panel-heading"><div><p className="eyebrow">LIVE SESSION</p><h2>Recent analysis</h2></div><button className="text-button" onClick={() => window.dispatchEvent(new CustomEvent('project-k-nav', { detail: 'session' }))}>View all <span>→</span></button></div><RecentActivity items={items} onSelect={onSelect} /></section>
  </>
}

function GitHubPage() {
  return <>
    <div className="page-title-row"><div><p className="eyebrow">INTEGRATIONS / GITHUB ACTIONS</p><h1>Workflow failures</h1><p className="page-subtitle">Automatic analyses are returned to the originating GitHub Actions run.</p></div><StatusBadge tone="neutral">Run summary</StatusBadge></div>
    <section className="panel empty-state github-empty"><span className="empty-icon">⌘</span><h2>Review automatic analysis in GitHub Actions</h2><p>When a configured build or test job fails, Project K analyzes a bounded log excerpt and adds the structured response to that run’s job summary. The dashboard does not have GitHub repository authorization, so it does not fetch or expose workflow results from private repositories.</p><a href="https://github.com/NithyaShree581/Project-K/actions" target="_blank" rel="noreferrer" className="button-secondary">Open GitHub Actions ↗</a></section>
  </>
}

function SessionPage({ items, onSelect }) {
  return <><div className="page-title-row"><div><p className="eyebrow">SESSION / ACTIVITY</p><h1>Recent manual analysis activity</h1><p className="page-subtitle">Manual results live in this browser session only. Automatic results are in their originating GitHub Actions run summaries.</p></div><StatusBadge tone="neutral">{items.length} {items.length === 1 ? 'result' : 'results'}</StatusBadge></div><section className="panel session-panel"><RecentActivity items={items} onSelect={onSelect} /></section></>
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
  const [sessionToken, setSessionToken] = useState('')
  const [sessionUser, setSessionUser] = useState('')
  const [authInput, setAuthInput] = useState('')
  const [authBusy, setAuthBusy] = useState(false)
  const [authError, setAuthError] = useState('')

  const refreshHealth = useCallback(async () => {
    try { setHealth(await getHealth()) } catch { setHealth(null) } finally { setHealthLoading(false) }
  }, [])

  useEffect(() => {
    refreshHealth()
    const timer = window.setInterval(refreshHealth, 30000)
    return () => window.clearInterval(timer)
  }, [refreshHealth])

  useEffect(() => {
    const navigate = (event) => setPage(event.detail)
    window.addEventListener('project-k-nav', navigate)
    return () => window.removeEventListener('project-k-nav', navigate)
  }, [])

  const selectedItem = selected === false ? null : selected || items[0] || null

  const handleLogin = async (event) => {
    event.preventDefault()
    setAuthBusy(true)
    setAuthError('')
    try {
      const response = await authenticateSession(authInput)
      setSessionToken(authInput.trim())
      setSessionUser(response.user_id)
      setAuthInput('')
    } catch (error) {
      setAuthError(error.message)
    } finally {
      setAuthBusy(false)
    }
  }

  const handleLogout = () => {
    setSessionToken('')
    setSessionUser('')
    setItems([])
    setSelected(null)
    setNotice('')
    setPage('overview')
  }

  const handleAnalyze = async (file) => {
    setBusy(true)
    setUploadProgress(0)
    setNotice('Uploading the selected log…')
    setSelected(false)
    try {
      const result = await analyzeFile(file, {
        maxSizeMb: health?.max_upload_size_mb || 5,
        token: sessionToken,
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
      <nav className="main-nav" aria-label="Main navigation">{NAV_ITEMS.map((item) => <button key={item.id} className={`nav-link ${page === item.id ? 'active' : ''}`} onClick={() => setPage(item.id)}><span>{item.icon}</span>{item.label}</button>)}</nav>
      <div className="sidebar-bottom"><div className="sidebar-note"><span className={`backend-light ${health ? 'online' : ''}`} /><div><strong>{health ? 'API connected' : healthLoading ? 'Connecting…' : 'API offline'}</strong><small>FastAPI · local service</small></div></div><p className="sidebar-footnote">Analysis is temporary.<br />No permanent result history.</p></div>
    </aside>
    <main className="main-content">
      <header className="topbar"><div className="breadcrumb"><span>PROJECT K</span><i>/</i><strong>{NAV_ITEMS.find((item) => item.id === page)?.label}</strong></div><div className="topbar-right"><span className="private-label"><i />{sessionUser ? ` Signed in as ${sessionUser}` : ' Sign in required'}</span>{sessionToken && <button className="text-button" onClick={handleLogout}>Sign out</button>}<span className="avatar">K</span></div></header>
      <div className="content-wrap">
        {!sessionToken ? <section className="panel auth-card"><p className="eyebrow">PRIVATE WORKSPACE</p><h1>Sign in to Project K</h1><p className="muted">Enter the personal token provisioned for your account. It stays in memory for this browser tab and is sent only to the configured HTTPS backend.</p><form onSubmit={handleLogin}><label htmlFor="project-k-token">User token</label><input id="project-k-token" type="password" autoComplete="current-password" value={authInput} onChange={(event) => setAuthInput(event.target.value)} required /><button className="primary-button" type="submit" disabled={authBusy}>{authBusy ? 'Checking token…' : 'Sign in'} <span aria-hidden="true">→</span></button></form>{authError && <p className="notice notice-error" role="alert">{authError}</p>}</section> : <>
        <ProviderStatus health={health} loading={healthLoading} />
        {notice && page === 'overview' && <div className={`notice ${notice.startsWith('Analysis returned') ? 'notice-success' : notice.startsWith('Rules ran') ? 'notice-warning' : 'notice-info'}`} role="status">{busy && <span className="spinner" />}{notice}{busy && uploadProgress > 0 && <span className="progress-value">{uploadProgress}% uploaded</span>}{!busy && <button aria-label="Dismiss status" onClick={() => setNotice('')}>×</button>}</div>}
        {page === 'overview' && <>
          <DashboardOverview items={items} health={health} busy={busy} onSelect={handleAnalyze} />
          {busy && <div className="panel analyzing-state"><span className="spinner large" /><div><strong>{uploadProgress > 0 ? `Uploading log · ${uploadProgress}%` : 'Waiting for backend analysis'}</strong><p>Project K is processing the request. Provider details appear only when returned by FastAPI.</p></div></div>}
          {selectedItem && !busy && <AnalysisResults item={selectedItem} />}
        </>}
        {page === 'github' && <GitHubPage />}
        {page === 'session' && <SessionPage items={items} onSelect={chooseItem} />}
      <footer className="app-footer"><span>Project K · CI/CD failure analyzer</span><span>Browser activity is temporary; automatic results stay in GitHub run summaries.</span></footer>
        </>}
      </div>
    </main>
  </div>
}

export default App
