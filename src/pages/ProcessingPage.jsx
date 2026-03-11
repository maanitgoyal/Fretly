import { useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { startSeparation } from '../api/client'
import useJobStore from '../store/jobStore'
import useJobPoller from '../hooks/useJobPoller'

const STATUS_COPY = {
  pending:      { label: 'Queued',              sub: 'Waiting to start…' },
  downloading:  { label: 'Downloading audio',   sub: 'Fetching from YouTube…' },
  uploading:    { label: 'Uploading',           sub: 'Saving your file…' },
  separating:   { label: 'Separating stems',    sub: 'Demucs is splitting vocals, drums, bass & guitar…' },
  transcribing: { label: 'Transcribing',        sub: 'Detecting pitches and building guitar tabs…' },
  analyzing:    { label: 'Analysing with AI',   sub: 'Gemini is identifying chords, key & difficulty…' },
}

const STEPS = ['separating', 'transcribing', 'analyzing']

export default function ProcessingPage() {
  const { jobId }    = useParams()
  const navigate     = useNavigate()
  const store        = useJobStore()
  const backendStatus = useJobStore(s => s.backendStatus)
  const step          = useJobStore(s => s.step)
  const error         = useJobStore(s => s.error)
  const progress      = useJobStore(s => s.progress)
  const progressLabel = useJobStore(s => s.progressLabel)

  // Poll until stems are ready or an error occurs
  useJobPoller(jobId, job => {
    return job.status === 'pending' && job.stems?.stems
  })

  // Navigate when stems are ready
  useEffect(() => {
    if (step === 'stems_ready') {
      navigate(`/stems/${jobId}`, { replace: true })
    }
  }, [step, jobId])

  if (error) {
    return <ErrorView error={error} onRetry={() => navigate('/')} />
  }

  const copy    = STATUS_COPY[backendStatus] ?? { label: 'Processing…', sub: 'Hang tight…' }
  const stepIdx = STEPS.indexOf(backendStatus)

  return (
    <div className="mx-auto max-w-lg px-6 py-24 text-center animate-fade-in">

      {/* Animated orb */}
      <div className="relative mx-auto mb-10 h-24 w-24">
        <div className="absolute inset-0 animate-ping rounded-full bg-orange-500/20" />
        <div className="absolute inset-2 animate-pulse-slow rounded-full bg-orange-500/30" />
        <div className="absolute inset-4 flex items-center justify-center rounded-full bg-orange-500/40">
          <svg viewBox="0 0 24 24" fill="none" stroke="#f97316" strokeWidth="1.5" className="h-8 w-8">
            <path d="M9 18V5l12-2v13" />
            <circle cx="6" cy="18" r="3" />
            <circle cx="18" cy="16" r="3" />
          </svg>
        </div>
      </div>

      {/* Title + track name */}
      {store.title && (
        <p className="mb-1 text-xs uppercase tracking-widest text-zinc-600">
          {store.title}
        </p>
      )}
      <h2 className="mb-2 text-2xl font-bold text-zinc-100">{copy.label}</h2>
      <p className="mb-6 text-zinc-500">{copy.sub}</p>

      {/* Progress bar, visible during separating/transcribing */}
      {['separating', 'transcribing', 'analyzing'].includes(backendStatus) && (
        <div className="mb-8 w-full">
          <div className="mb-1.5 flex justify-between text-xs text-zinc-600">
            <span>{progressLabel || 'Starting…'}</span>
            <span>{Math.round(progress)}%</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
            <div
              className="h-full rounded-full bg-orange-500 transition-all duration-500 ease-out"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      {/* Step indicators */}
      <div className="flex items-center justify-center gap-2">
        {STEPS.map((s, i) => {
          const done    = stepIdx > i
          const active  = stepIdx === i
          return (
            <div key={s} className="flex items-center gap-2">
              <div className={`h-2.5 w-2.5 rounded-full transition-all duration-500 ${
                done   ? 'bg-green-500' :
                active ? 'bg-orange-500 animate-pulse' :
                         'bg-zinc-700'
              }`} />
              {i < STEPS.length - 1 && (
                <div className={`h-px w-8 transition-all duration-500 ${done ? 'bg-green-500/50' : 'bg-zinc-800'}`} />
              )}
            </div>
          )
        })}
      </div>

      {/* Step labels */}
      <div className="mt-3 flex justify-center gap-1 text-xs text-zinc-700">
        <span className="w-16 text-center">Separate</span>
        <span className="w-16 text-center">Transcribe</span>
        <span className="w-16 text-center">Analyse</span>
      </div>
    </div>
  )
}

function ErrorView({ error, onRetry }) {
  return (
    <div className="mx-auto max-w-md px-6 py-24 text-center animate-fade-in">
      <div className="mb-6 text-5xl">⚠️</div>
      <h2 className="mb-2 text-xl font-bold text-zinc-100">Something went wrong</h2>
      <p className="mb-8 text-zinc-500">{error}</p>
      <button onClick={onRetry} className="btn-primary">
        Try again
      </button>
    </div>
  )
}
