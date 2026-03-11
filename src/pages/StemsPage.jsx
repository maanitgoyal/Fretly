import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { startTranscription, startAnalysis } from '../api/client'
import useJobStore from '../store/jobStore'
import useJobPoller from '../hooks/useJobPoller'
import StemCard from '../components/StemCard'

const STEM_ORDER = ['guitar', 'vocals', 'bass', 'drums']
const TRANSCRIBABLE = ['guitar', 'vocals', 'bass']

export default function StemsPage() {
  const { jobId }   = useParams()
  const navigate    = useNavigate()
  const store       = useJobStore()
  const stems       = useJobStore(s => s.stems)
  const chosenStem  = useJobStore(s => s.chosenStem)
  const step        = useJobStore(s => s.step)
  const error       = useJobStore(s => s.error)

  const [loading, setLoading] = useState(false)
  const [localError, setLocalError] = useState(null)

  // Resume polling if we arrived here mid-transcription from a page refresh
  useJobPoller(
    step === 'transcribing' ? jobId : null,
    job => job.status === 'complete'
  )

  // Navigate to results once analysis completes
  useEffect(() => {
    if (step === 'complete') {
      navigate(`/results/${jobId}`, { replace: true })
    }
  }, [step, jobId])

  async function handleTranscribe() {
    setLoading(true)
    setLocalError(null)
    store.setTranscribing()
    try {
      await startTranscription(jobId, chosenStem)
      // Analysis is kicked off automatically on the backend after transcription,
      // but we also call it explicitly so the frontend stays in sync
      // (the backend will no-op if already running)
    } catch (err) {
      setLocalError(err.message)
      setLoading(false)
    }
  }

  if (!stems) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <p className="text-zinc-600">Loading stems…</p>
      </div>
    )
  }

  if (error || localError) {
    return (
      <div className="mx-auto max-w-md px-6 py-24 text-center">
        <p className="mb-4 text-red-400">{error ?? localError}</p>
        <button onClick={() => navigate('/')} className="btn-ghost">Back to start</button>
      </div>
    )
  }

  // If we're transcribing, show progress overlay
  if (step === 'transcribing') {
    return <TranscribingOverlay stem={chosenStem} />
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-12 animate-fade-in">

      <div className="mb-8">
        <h2 className="mb-1 text-2xl font-bold text-zinc-100">Pick a stem to transcribe</h2>
        <p className="text-zinc-500">
          {store.title && <span className="text-zinc-400">{store.title} · </span>}
          Listen to each separated track, then choose the one you want to get guitar tabs for.
        </p>
      </div>

      {/* Stem grid */}
      <div className="mb-8 grid gap-4 sm:grid-cols-2">
        {STEM_ORDER.filter(s => stems[s]).map(stemKey => (
          <StemCard
            key={stemKey}
            stem={stemKey}
            stemData={stems[stemKey]}
            selected={chosenStem === stemKey}
            onSelect={TRANSCRIBABLE.includes(stemKey) ? () => store.setChosenStem(stemKey) : undefined}
            disabled={!TRANSCRIBABLE.includes(stemKey)}
          />
        ))}
      </div>

      {/* Transcribe button */}
      <div className="flex items-center justify-between rounded-2xl border border-zinc-800 bg-zinc-900/50 p-5">
        <div>
          <p className="font-semibold text-zinc-100">
            Transcribe <span className="text-orange-400">{chosenStem}</span>
          </p>
          <p className="text-sm text-zinc-500">
            Pitch detection → MIDI → guitar tabs + Gemini AI analysis
          </p>
        </div>
        <button
          onClick={handleTranscribe}
          disabled={loading}
          className="btn-primary"
        >
          {loading ? 'Starting…' : 'Transcribe →'}
        </button>
      </div>
    </div>
  )
}

function TranscribingOverlay({ stem }) {
  const progress      = useJobStore(s => s.progress)
  const progressLabel = useJobStore(s => s.progressLabel)

  return (
    <div className="mx-auto max-w-lg px-6 py-24 text-center animate-fade-in">
      <div className="relative mx-auto mb-8 h-20 w-20">
        <div className="absolute inset-0 animate-ping rounded-full bg-orange-500/20" />
        <div className="absolute inset-3 flex items-center justify-center rounded-full bg-orange-500/20">
          <svg viewBox="0 0 24 24" fill="none" stroke="#f97316" strokeWidth="1.5" className="h-8 w-8">
            <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
          </svg>
        </div>
      </div>
      <h2 className="mb-2 text-xl font-bold text-zinc-100">Transcribing {stem}…</h2>
      <p className="mb-6 text-zinc-500">
        Detecting pitches, building guitar tabs, and asking Gemini to analyse chords.
      </p>

      <div className="w-full">
        <div className="mb-1.5 flex justify-between text-xs text-zinc-600">
          <span>{progressLabel || 'Processing…'}</span>
          <span>{Math.round(progress)}%</span>
        </div>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
          <div
            className="h-full rounded-full bg-orange-500 transition-all duration-500 ease-out"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>
    </div>
  )
}
