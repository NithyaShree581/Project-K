export function safeWorkflowUrl(metadata) {
  if (!metadata || !/^[A-Za-z0-9-]{1,39}\/[A-Za-z0-9_.-]{1,100}$/.test(metadata.repository || '') || !/^\d{1,24}$/.test(String(metadata.workflow_run_id || ''))) return null
  return `https://github.com/${metadata.repository}/actions/runs/${metadata.workflow_run_id}`
}
