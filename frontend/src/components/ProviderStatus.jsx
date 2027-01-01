import StatusBadge from './StatusBadge'

export default function ProviderStatus({ health, loading }) {
  if (loading) return <div className="provider-strip muted">Checking backend and AI configuration…</div>
  if (!health) return <div className="provider-strip"><StatusBadge tone="danger">Backend offline</StatusBadge><span>Start FastAPI to analyze logs.</span></div>
  return (
    <div className="provider-strip" aria-label="Provider configuration">
      <StatusBadge tone="success">Backend connected</StatusBadge>
      {(health.ai_providers || []).map((provider) => (
        <span className="provider-chip" key={provider.provider}>
          <i className={`provider-dot ${provider.configured && provider.enabled ? 'is-ready' : ''}`} />
          <strong>{provider.provider}</strong>
          <small>{provider.configured && provider.enabled ? 'configured' : provider.enabled ? 'key missing' : 'disabled'}</small>
        </span>
      ))}
    </div>
  )
}
