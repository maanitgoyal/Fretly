import { useState } from 'react'
import { exportJob } from '../api/client'

/**
 * PDF / plain-text / MIDI export buttons.
 *
 * Props:
 *   jobId    – string
 *   midiUrl  – string|null  (if available, link directly instead of POST)
 */
export default function ExportButtons({ jobId, midiUrl }) {
  const [loading, setLoading] = useState(null)
  const [error,   setError]   = useState(null)

  async function handleExport(format) {
    setLoading(format)
    setError(null)
    try {
      if (format === 'midi') {
        // If we have a direct Cloudinary URL, open it directly
        if (midiUrl) {
          window.open(midiUrl, '_blank')
          return
        }
        const data = await exportJob(jobId, 'midi')
        window.open(data.midi_url, '_blank')
        return
      }

      const blob = await exportJob(jobId, format)
      const url  = URL.createObjectURL(blob)
      const a    = document.createElement('a')
      a.href     = url
      a.download = `fretly-tab.${format === 'pdf' ? 'pdf' : 'txt'}`
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className="card">
      <h3 className="mb-4 text-sm font-semibold uppercase tracking-wider text-zinc-500">
        Export
      </h3>

      <div className="flex flex-wrap gap-3">
        <ExportBtn
          label="PDF"
          icon={<PdfIcon />}
          loading={loading === 'pdf'}
          onClick={() => handleExport('pdf')}
        />
        <ExportBtn
          label="Plain Text"
          icon={<TxtIcon />}
          loading={loading === 'text'}
          onClick={() => handleExport('text')}
        />
        <ExportBtn
          label="MIDI"
          icon={<MidiIcon />}
          loading={loading === 'midi'}
          onClick={() => handleExport('midi')}
          disabled={!midiUrl}
        />
      </div>

      {error && (
        <p className="mt-3 text-sm text-red-400">{error}</p>
      )}
    </div>
  )
}

function ExportBtn({ label, icon, loading, onClick, disabled }) {
  return (
    <button
      onClick={onClick}
      disabled={loading || disabled}
      className="btn-ghost"
    >
      {loading ? <Spinner /> : icon}
      {label}
    </button>
  )
}

function Spinner() {
  return (
    <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="12" cy="12" r="10" strokeOpacity="0.25" />
      <path d="M12 2a10 10 0 0 1 10 10" />
    </svg>
  )
}

function PdfIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-4 w-4">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="9" y1="15" x2="15" y2="15" />
      <line x1="9" y1="11" x2="15" y2="11" />
    </svg>
  )
}

function TxtIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-4 w-4">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="8" y1="13" x2="16" y2="13" />
      <line x1="8" y1="17" x2="16" y2="17" />
    </svg>
  )
}

function MidiIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-4 w-4">
      <path d="M9 18V5l12-2v13" />
      <circle cx="6" cy="18" r="3" />
      <circle cx="18" cy="16" r="3" />
    </svg>
  )
}
