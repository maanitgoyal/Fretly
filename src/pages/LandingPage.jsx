import { useState, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { uploadFile, extractUrl, startSeparation } from '../api/client'
import useJobStore from '../store/jobStore'

const ACCEPTED = ['.mp3', '.wav']

export default function LandingPage() {
  const navigate = useNavigate()
  const store    = useJobStore()

  const [tab,       setTab]       = useState('file')   // 'file' | 'url'
  const [url,       setUrl]       = useState('')
  const [dragging,  setDragging]  = useState(false)
  const [file,      setFile]      = useState(null)
  const [error,     setError]     = useState(null)
  const [loading,   setLoading]   = useState(false)
  const fileInputRef = useRef(null)

  // ── Drag & Drop ──────────────────────────────────────────────────────
  const onDragOver = useCallback(e => {
    e.preventDefault()
    setDragging(true)
  }, [])

  const onDragLeave = useCallback(() => setDragging(false), [])

  const onDrop = useCallback(e => {
    e.preventDefault()
    setDragging(false)
    const dropped = e.dataTransfer.files[0]
    if (dropped) validateAndSetFile(dropped)
  }, [])

  function validateAndSetFile(f) {
    const ok = f.name.endsWith('.mp3') || f.name.endsWith('.wav')
    if (!ok) {
      setError('Only MP3 and WAV files are supported.')
      return
    }
    setError(null)
    setFile(f)
  }

  // ── Submit ───────────────────────────────────────────────────────────
  async function handleSubmit() {
    setError(null)
    setLoading(true)
    store.setUploading()

    try {
      let jobId, title

      if (tab === 'file') {
        if (!file) { setError('Please select a file.'); return }
        const res = await uploadFile(file)
        jobId = res.job_id
        title = res.title
      } else {
        if (!url.trim()) { setError('Please enter a YouTube URL.'); return }
        const res = await extractUrl(url.trim())
        jobId = res.job_id
        title = res.title ?? 'Downloading…'
      }

      store.setJobStarted(jobId, title)

      // Immediately kick off separation (for file uploads it's ready right away;
      // for URL downloads the backend will queue it after the download)
      await startSeparation(jobId)

      navigate(`/processing/${jobId}`)
    } catch (err) {
      setError(err.message)
      store.setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl px-6 py-20 animate-fade-in">

      {/* Hero */}
      <div className="mb-12 text-center">
        <h1 className="mb-4 text-5xl font-bold tracking-tight">
          <span className="bg-gradient-to-r from-orange-400 to-orange-600 bg-clip-text text-transparent">
            Fretly
          </span>
        </h1>
        <p className="text-lg text-zinc-400">
          Upload any song → AI separates the instruments → get guitar tabs, chords & practice tips.
        </p>
      </div>

      {/* Card */}
      <div className="card space-y-6">

        {/* Tab switcher */}
        <div className="flex rounded-xl bg-zinc-800 p-1">
          {[['file', 'Upload File'], ['url', 'YouTube URL']].map(([key, label]) => (
            <button
              key={key}
              onClick={() => { setTab(key); setError(null) }}
              className={`flex-1 rounded-lg py-2.5 text-sm font-medium transition-all ${
                tab === key
                  ? 'bg-zinc-700 text-zinc-100 shadow-sm'
                  : 'text-zinc-500 hover:text-zinc-300'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* File upload */}
        {tab === 'file' && (
          <div
            onDragOver={onDragOver}
            onDragLeave={onDragLeave}
            onDrop={onDrop}
            onClick={() => fileInputRef.current?.click()}
            className={`flex cursor-pointer flex-col items-center justify-center gap-4 rounded-xl
              border-2 border-dashed px-6 py-12 text-center transition-all
              ${dragging
                ? 'border-orange-500 bg-orange-500/5'
                : file
                  ? 'border-green-500/50 bg-green-500/5'
                  : 'border-zinc-700 hover:border-zinc-500'
              }`}
          >
            {file ? (
              <>
                <FileIcon className="h-10 w-10 text-green-400" />
                <div>
                  <p className="font-medium text-zinc-100">{file.name}</p>
                  <p className="text-sm text-zinc-500">{(file.size / 1e6).toFixed(1)} MB</p>
                </div>
                <p className="text-xs text-zinc-600">Click to change file</p>
              </>
            ) : (
              <>
                <UploadIcon className="h-10 w-10 text-zinc-600" />
                <div>
                  <p className="font-medium text-zinc-300">Drop your audio file here</p>
                  <p className="text-sm text-zinc-500">or click to browse, MP3 or WAV up to 50 MB</p>
                </div>
              </>
            )}
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp3,.wav,audio/mpeg,audio/wav"
              className="hidden"
              onChange={e => e.target.files[0] && validateAndSetFile(e.target.files[0])}
            />
          </div>
        )}

        {/* URL input */}
        {tab === 'url' && (
          <div className="space-y-3">
            <input
              type="url"
              value={url}
              onChange={e => setUrl(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSubmit()}
              placeholder="https://www.youtube.com/watch?v=..."
              className="input"
              autoFocus
            />
            <p className="text-xs text-zinc-600">
              Supports YouTube and most platforms supported by yt-dlp.
            </p>
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-400">
            {error}
          </div>
        )}

        {/* Submit */}
        <button
          onClick={handleSubmit}
          disabled={loading || (tab === 'file' ? !file : !url.trim())}
          className="btn-primary w-full justify-center py-3 text-base"
        >
          {loading ? (
            <>
              <Spinner />
              {tab === 'file' ? 'Uploading…' : 'Starting…'}
            </>
          ) : (
            <>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-5 w-5">
                <path d="M9 18V5l12-2v13" />
                <circle cx="6" cy="18" r="3" />
                <circle cx="18" cy="16" r="3" />
              </svg>
              Transcribe
            </>
          )}
        </button>
      </div>

      {/* Footer note */}
      <p className="mt-8 text-center text-xs text-zinc-700">
        Powered by Demucs · pyin · Gemini AI · Custom Chord CNN
      </p>
    </div>
  )
}

function UploadIcon({ className }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className={className}>
      <polyline points="16 16 12 12 8 16" />
      <line x1="12" y1="12" x2="12" y2="21" />
      <path d="M20.39 18.39A5 5 0 0 0 18 9h-1.26A8 8 0 1 0 3 16.3" />
    </svg>
  )
}

function FileIcon({ className }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className={className}>
      <path d="M9 18V5l12-2v13" />
      <circle cx="6" cy="18" r="3" />
      <circle cx="18" cy="16" r="3" />
    </svg>
  )
}

function Spinner() {
  return (
    <svg className="h-5 w-5 animate-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="12" cy="12" r="10" strokeOpacity="0.25" />
      <path d="M12 2a10 10 0 0 1 10 10" />
    </svg>
  )
}
