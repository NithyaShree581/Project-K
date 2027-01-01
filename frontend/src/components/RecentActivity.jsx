import StatusBadge from './StatusBadge'

export default function RecentActivity({ items = [], onSelect }) {
  if (!items.length) return <div className="empty-state compact"><span className="empty-icon">◷</span><strong>No manual analyses in this session</strong><p>Uploaded logs appear here while this browser is open. Automatic workflow results stay in their GitHub Actions run summaries.</p></div>
  return <div className="activity-list">{items.slice(0, 8).map((item) => {
    return <article className="activity-item" key={item.failure_id}>
      <button type="button" className="activity-main" onClick={() => onSelect?.(item)}>
        <span className={`activity-mark ${item.analysis?.analysis_completed ? 'mark-ok' : 'mark-fail'}`}>{item.analysis?.analysis_completed ? '✓' : '!'}</span>
        <span className="activity-copy"><strong>{item.filename || 'Uploaded log'}</strong><small>{item.receivedAt ? new Date(item.receivedAt).toLocaleTimeString() : 'Manual upload'}</small></span>
      </button>
      <div className="activity-tail"><span className="activity-category">{item.analysis?.failure_category || 'Analysis unavailable'}</span><StatusBadge tone={item.analysis?.analysis_completed ? 'success' : 'warning'}>Manual</StatusBadge></div>
    </article>
  })}</div>
}
