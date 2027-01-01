import StatusBadge from './StatusBadge'
import { safeWorkflowUrl } from '../services/github'

export default function RecentActivity({ items = [], onSelect }) {
  if (!items.length) return <div className="empty-state compact"><span className="empty-icon">◷</span><strong>No analyses in this session</strong><p>Uploaded logs and GitHub failures will appear here while this app is open.</p></div>
  return <div className="activity-list">{items.slice(0, 8).map((item) => {
    const metadata = item.metadata
    const workflowUrl = safeWorkflowUrl(metadata)
    return <article className="activity-item" key={item.failure_id}>
      <button type="button" className="activity-main" onClick={() => onSelect?.(item)}>
        <span className={`activity-mark ${item.analysis?.analysis_completed ? 'mark-ok' : 'mark-fail'}`}>{item.analysis?.analysis_completed ? '✓' : '!'}</span>
        <span className="activity-copy"><strong>{metadata ? `${metadata.repository} · ${metadata.workflow_name}` : item.filename || 'Uploaded log'}</strong><small>{metadata ? `${metadata.branch} · run #${metadata.run_number}` : item.receivedAt ? new Date(item.receivedAt).toLocaleTimeString() : 'Manual upload'}</small></span>
      </button>
      <div className="activity-tail"><span className="activity-category">{item.analysis?.failure_category || 'Analysis unavailable'}</span><StatusBadge tone={item.analysis?.analysis_completed ? 'success' : 'warning'}>{metadata ? 'GitHub' : 'Manual'}</StatusBadge>{workflowUrl && <a href={workflowUrl} target="_blank" rel="noreferrer" aria-label="Open workflow run in GitHub">↗</a>}</div>
    </article>
  })}</div>
}
