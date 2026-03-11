const BASE = import.meta.env.VITE_API_URL ?? ''

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options)
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail ?? `HTTP ${res.status}`)
  }
  // 204 No Content
  if (res.status === 204) return null
  return res.json()
}

// ── Upload ──────────────────────────────────────────────────────────────────

export function uploadFile(file) {
  const form = new FormData()
  form.append('file', file)
  return request('/api/upload', { method: 'POST', body: form })
}

export function extractUrl(url) {
  return request('/api/extract-url', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })
}

// ── Job lifecycle ────────────────────────────────────────────────────────────

export function getJob(jobId) {
  return request(`/api/job/${jobId}`)
}

export function startSeparation(jobId) {
  return request(`/api/separate/${jobId}`, { method: 'POST' })
}

export function startTranscription(jobId, stem = 'guitar') {
  return request(`/api/transcribe/${jobId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ stem }),
  })
}

export function startAnalysis(jobId) {
  return request(`/api/analyze/${jobId}`, { method: 'POST' })
}

// ── Export ───────────────────────────────────────────────────────────────────

export function getExportUrl(jobId, format) {
  return `${BASE}/api/export/${jobId}?format=${format}`
}

export async function exportJob(jobId, format) {
  const res = await fetch(`${BASE}/api/export/${jobId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ format }),
  })
  if (!res.ok) throw new Error(`Export failed: HTTP ${res.status}`)
  if (format === 'midi') return res.json()  // returns { midi_url }
  return res.blob()
}
