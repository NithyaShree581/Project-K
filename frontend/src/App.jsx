
import { useRef, useState } from 'react'
import './App.css'

const API_URL = 'http://127.0.0.1:8000'

function App() {
  const [file, setFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [notice, setNotice] = useState('')
  const [result, setResult] = useState(null)
  const fileInput = useRef(null)

  const handleFileChange = (event) => {
    const selectedFile = event.target.files?.[0]

    if (selectedFile) {
      setFile(selectedFile)
      setResult(null)
      setNotice('')
    }
  }

  const handleUploadAndAnalyze = async () => {
    if (!file) {
      setNotice('Please select a .txt or .log file first.')
      return
    }

    try {
      setLoading(true)
      setNotice('')
      setResult(null)

      // Step 1: Upload log to FastAPI
      const formData = new FormData()
      formData.append('file', file)

      const uploadResponse = await fetch(
        `${API_URL}/api/logs/upload`,
        {
          method: 'POST',
          body: formData
        }
      )

      const uploadData = await uploadResponse.json()

      if (!uploadResponse.ok) {
        throw new Error(uploadData.detail || 'Upload failed.')
      }

      // Step 2: Request Python log analysis
      const analysisResponse = await fetch(
        `${API_URL}/api/logs/${uploadData.failure_id}/analyze`,
        {
          method: 'POST'
        }
      )

      const analysisData = await analysisResponse.json()

      if (!analysisResponse.ok) {
        throw new Error(analysisData.detail || 'Analysis failed.')
      }

      setResult(analysisData)
      setNotice('Log uploaded and analyzed successfully!')

    } catch (error) {
      setNotice(`Error: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  const analysis = result?.analysis

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">K</div>
          <div>
            <strong>Project K</strong>
            <span>Pipeline Analyzer</span>
          </div>
        </div>

        <nav>
          <a className="nav-link active" href="#overview">Overview</a>
          <a className="nav-link" href="#upload">Upload Logs</a>
          <a className="nav-link" href="#results">Analysis Results</a>
        </nav>

        <div className="sidebar-note">
          <span className="status-dot" />
          Local development
          <small>Backend connected</small>
        </div>
      </aside>

      <main className="main-content" id="overview">
        <header className="topbar">
          <div>
            <p className="eyebrow">WORKSPACE / OVERVIEW</p>
            <h1>Pipeline Overview</h1>
            <p>Understand pipeline failures without digging through lengthy logs.</p>
          </div>
          <div className="user-chip">Developer Workspace</div>
        </header>

        <section className="stats-grid">
          <div className="stat-card">
            <span>Pipeline Runs</span>
            <h2>—</h2>
            <p>GitHub integration pending</p>
          </div>

          <div className="stat-card">
            <span>Failed Pipelines</span>
            <h2>—</h2>
            <p>GitHub integration pending</p>
          </div>

          <div className="stat-card">
            <span>Current Analysis</span>
            <h2>{result ? '1' : '0'}</h2>
            <p>{result ? 'Analysis completed' : 'No analysis yet'}</p>
          </div>
        </section>

        <section className="content-grid">
          <div className="panel upload-panel" id="upload">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">GET STARTED</p>
                <h2>Analyze a pipeline log</h2>
              </div>
              <span className="panel-icon">↑</span>
            </div>

            <p className="muted">
              Upload a failed CI/CD pipeline log for automatic analysis.
            </p>

            <div
              className="upload-area"
              onClick={() => fileInput.current?.click()}
            >
              <div className="upload-symbol">↥</div>
              <strong>Choose your log file</strong>
              <span>TXT or LOG files</span>

              <input
                ref={fileInput}
                type="file"
                accept=".txt,.log"
                onChange={handleFileChange}
                hidden
              />
            </div>

            {file && (
              <p className="selected-file">
                Selected: {file.name}
              </p>
            )}

            <button
              className="primary-button"
              onClick={handleUploadAndAnalyze}
              disabled={loading}
            >
              {loading ? 'Analyzing...' : 'Upload & Analyze'}
            </button>

            {notice && <p className="notice">{notice}</p>}
          </div>

          <div className="panel sample-panel">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">HOW IT WORKS</p>
                <h2>Analysis pipeline</h2>
              </div>
            </div>

            <div className="workflow-step">
              <span>01</span>
              <div>
                <strong>Upload log</strong>
                <p>FastAPI receives the pipeline log.</p>
              </div>
            </div>

            <div className="workflow-step">
              <span>02</span>
              <div>
                <strong>Extract errors</strong>
                <p>Python identifies relevant error messages.</p>
              </div>
            </div>

            <div className="workflow-step">
              <span>03</span>
              <div>
                <strong>Analyze failure</strong>
                <p>Rules check known errors first; AI providers explain ambiguous failures.</p>
              </div>
            </div>

            <div className="workflow-step">
              <span>04</span>
              <div>
                <strong>Display results</strong>
                <p>Dashboard presents the analysis.</p>
              </div>
            </div>
          </div>
        </section>

        {result && analysis && (
          <section className="panel results-panel" id="results">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">PYTHON ANALYSIS ENGINE</p>
                <h2>Analysis Results</h2>
              </div>
              <span className="sample-tag">COMPLETED</span>
            </div>

            <p className="muted">
              Failure ID: {result.failure_id}
            </p>

            <div className="result-section">
              <span>Failure Category</span>
              <h3>{analysis.failure_category}</h3>
            </div>

            <div className="result-section">
              <span>Detected Error</span>
              <code>{analysis.detected_error}</code>
            </div>

            <div className="result-section">
              <span>Likely Root Cause</span>
              <p>{analysis.likely_root_cause}</p>
            </div>

            <div className="result-section">
              <span>Suggested Solution</span>
                {(Array.isArray(analysis.suggested_solution)
                  ? analysis.suggested_solution
                  : [analysis.suggested_solution]).map((solution, index) => (
                  <p key={index}>{solution}</p>
                ))}
            </div>

            <div className="result-section">
              <span>Analysis source</span>
              <p>{analysis.analysis_source || 'rules'}{analysis.provider ? ` · ${analysis.provider} / ${analysis.model}` : ''}</p>
            </div>

            <div className="result-section">
              <span>Relevant Log Lines</span>
              {analysis.matched_lines?.length > 0 ? (
                analysis.matched_lines.map((line, index) => (
                  <code key={index}>{line}</code>
                ))
              ) : (
                <p>No matching error lines extracted.</p>
              )}
            </div>
          </section>
        )}

        <footer>
          Project K · AI-powered CI/CD Pipeline Failure Analyzer
        </footer>
      </main>
    </div>
  )
}

export default App
