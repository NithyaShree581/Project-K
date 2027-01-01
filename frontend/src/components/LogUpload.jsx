import { useRef, useState } from 'react'
import { validateLogFile } from '../services/api'

function formatBytes(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export default function LogUpload({ maxSizeMb = 5, busy, onAnalyze }) {
  const input = useRef(null)
  const [file, setFile] = useState(null)
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState('')

  const chooseFile = (nextFile) => {
    setError('')
    const validationError = validateLogFile(nextFile, maxSizeMb)
    if (validationError) {
      setFile(null)
      setError(validationError)
      return
    }
    setFile(nextFile)
  }

  return (
    <section className="panel upload-panel" id="upload" aria-labelledby="upload-heading">
      <div className="panel-heading">
        <div><p className="eyebrow">MANUAL ANALYSIS</p><h2 id="upload-heading">Inspect a pipeline log</h2></div>
        <span className="panel-icon" aria-hidden="true">↥</span>
      </div>
      <p className="muted">Upload the relevant build or test output. The backend applies rules first and calls AI only when useful.</p>
      <div
        className={`drop-zone ${dragging ? 'is-dragging' : ''} ${file ? 'has-file' : ''}`}
        role="button"
        tabIndex={0}
        aria-label="Choose a text or log file"
        onClick={() => input.current?.click()}
        onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') input.current?.click() }}
        onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => { event.preventDefault(); setDragging(false); chooseFile(event.dataTransfer.files?.[0]) }}
      >
        <span className="drop-icon">{file ? '✓' : '⇧'}</span>
        <strong>{file ? file.name : 'Drop a log file here'}</strong>
        <span>{file ? `${formatBytes(file.size)} · ready to analyze` : `or click to browse · TXT / LOG · up to ${maxSizeMb} MB`}</span>
        <input ref={input} type="file" accept=".txt,.log,text/plain" hidden onChange={(event) => chooseFile(event.target.files?.[0])} />
      </div>
      {error && <p className="inline-error" role="alert">{error}</p>}
      <div className="upload-actions">
        <button className="button-secondary" type="button" onClick={() => { setFile(null); setError(''); if (input.current) input.current.value = '' }} disabled={busy || !file}>Clear</button>
        <button className="primary-button" type="button" onClick={() => file && onAnalyze(file)} disabled={busy || !file}>
          {busy ? 'Analyzing…' : 'Upload and analyze'} <span aria-hidden="true">→</span>
        </button>
      </div>
    </section>
  )
}
