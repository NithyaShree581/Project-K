const API_URL = (import.meta.env?.VITE_API_URL ?? (import.meta.env?.PROD ? '' : 'http://127.0.0.1:8000')).replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'request_failed' } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

function readJson(text, status) {
  try {
    return JSON.parse(text)
  } catch {
    throw new ApiError(`The backend returned an invalid response (${status || 'unknown status'}).`, {
      status,
      code: 'invalid_response',
    })
  }
}

function detailMessage(payload, fallback) {
  return typeof payload?.detail === 'string' ? payload.detail : fallback
}

export function validateLogFile(file, maxSizeMb = 5) {
  if (!file) return 'Choose a log file to continue.'
  if (!/\.(txt|log)$/i.test(file.name)) return 'Only .txt and .log files are supported.'
  if (!file.size) return 'The selected log file is empty.'
  if (file.size > maxSizeMb * 1024 * 1024) return `File exceeds the backend limit of ${maxSizeMb} MB.`
  return ''
}

export function secureUploadTransportError(apiUrl, pageUrl) {
  if (!pageUrl) return ''
  let target
  try {
    target = new URL(apiUrl || pageUrl, pageUrl)
  } catch {
    return 'The configured backend URL is invalid.'
  }
  const host = target.hostname.toLowerCase()
  const loopback = host === 'localhost' || host.endsWith('.localhost') || host === '127.0.0.1' || host === '[::1]' || host === '::1'
  if (target.protocol !== 'https:' && !loopback) return 'Remote log uploads require HTTPS. The configured backend connection is not encrypted.'
  return ''
}

function uploadFile(file, onProgress, token) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('POST', `${API_URL}/api/logs/upload`)
    if (token) request.setRequestHeader('Authorization', `Bearer ${token}`)
    request.timeout = 60000
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100))
    }
    request.onload = () => {
      let payload
      try {
        payload = readJson(request.responseText, request.status)
      } catch (error) {
        reject(error)
        return
      }
      if (request.status < 200 || request.status >= 300) {
        reject(new ApiError(detailMessage(payload, 'Upload failed.'), {
          status: request.status,
          code: request.status === 401 ? 'unauthorized' : 'upload_failed',
        }))
        return
      }
      if (!payload.failure_id) {
        reject(new ApiError('The backend did not return a failure ID.', { code: 'invalid_response' }))
        return
      }
      resolve(payload)
    }
    request.onerror = () => reject(new ApiError('Could not connect to the backend. Check that FastAPI is running.', { code: 'network_error' }))
    request.ontimeout = () => reject(new ApiError('Upload timed out. Try a smaller log file.', { code: 'timeout' }))
    const body = new FormData()
    body.append('file', file)
    request.send(body)
  })
}

async function requestJson(path, options = {}, timeoutMs = 15000) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${API_URL}${path}`, { ...options, signal: controller.signal })
    const payload = readJson(await response.text(), response.status)
    if (!response.ok) {
      const code = response.status === 401 ? 'unauthorized'
        : response.status === 503 ? 'provider_unavailable' : 'request_failed'
      throw new ApiError(detailMessage(payload, 'The backend could not complete the request.'), { status: response.status, code })
    }
    return payload
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error.name === 'AbortError') throw new ApiError('The backend request timed out. You can retry.', { code: 'timeout' })
    throw new ApiError('Could not connect to the backend. Check that FastAPI is running.', { code: 'network_error' })
  } finally {
    clearTimeout(timer)
  }
}

export async function analyzeFile(file, { maxSizeMb = 5, onUploadProgress = () => {}, onUploaded = () => {}, token } = {}) {
  const validationError = validateLogFile(file, maxSizeMb)
  if (validationError) throw new ApiError(validationError, { code: 'invalid_file' })
  const transportError = secureUploadTransportError(API_URL, globalThis.window?.location?.href)
  if (transportError) throw new ApiError(transportError, { code: 'insecure_transport' })
  const upload = await uploadFile(file, onUploadProgress, token)
  onUploaded(upload)
  const result = await requestJson(`/api/logs/${encodeURIComponent(upload.failure_id)}/analyze`, {
    method: 'POST', headers: token ? { Authorization: `Bearer ${token}` } : {},
  }, 180000)
  if (!result.analysis || !result.failure_id) {
    throw new ApiError('The backend returned an incomplete analysis.', { code: 'invalid_response' })
  }
  return { ...result, filename: file.name, source: 'manual' }
}

export async function authenticateSession(token) {
  const transportError = secureUploadTransportError(API_URL, globalThis.window?.location?.href)
  if (transportError) throw new ApiError(transportError, { code: 'insecure_transport' })
  if (!token?.trim()) throw new ApiError('Enter your Project K user token.', { code: 'unauthorized' })
  return requestJson('/api/auth/session', { headers: { Authorization: `Bearer ${token.trim()}` } })
}

export function getHealth() {
  return requestJson('/health')
}
