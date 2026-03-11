import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import useJobStore from '../store/jobStore'
import WaveformPlayer from '../components/WaveformPlayer'
import TabDisplay from '../components/TabDisplay'
import ChordTimeline from '../components/ChordTimeline'
import AnalysisPanel from '../components/AnalysisPanel'
import ExportButtons from '../components/ExportButtons'

export default function ResultsPage() {
  const { jobId }      = useParams()
  const navigate       = useNavigate()
  const store          = useJobStore()
  const stems          = useJobStore(s => s.stems)
  const chosenStem     = useJobStore(s => s.chosenStem)
  const transcription  = useJobStore(s => s.transcription)
  const analysis       = useJobStore(s => s.analysis)

  const [currentTime, setCurrentTime] = useState(0)

  const stemData = stems?.[chosenStem]

  if (!transcription) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center flex-col gap-4">
        <p className="text-zinc-500">No results yet.</p>
        <button onClick={() => navigate('/')} className="btn-ghost">Start over</button>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl px-6 py-10 animate-fade-in space-y-6">

      {/* Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h2 className="text-2xl font-bold text-zinc-100">
            {store.title ?? 'Transcription'}
          </h2>
          <p className="text-sm text-zinc-500 mt-0.5 capitalize">
            {chosenStem} stem · {store.duration ? `${Math.round(store.duration)}s` : ''}
          </p>
        </div>
        <button
          onClick={() => { store.reset(); navigate('/') }}
          className="btn-ghost text-sm"
        >
          + New song
        </button>
      </div>

      {/* Sticky audio player */}
      <div className="sticky top-16 z-40 rounded-2xl border border-zinc-800 bg-zinc-900/95 p-4 backdrop-blur-md shadow-2xl">
        <p className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-600">
          {chosenStem} · audio preview
        </p>
        <WaveformPlayer
          peaks={stemData?.waveform}
          audioUrl={stemData?.url}
          onTimeUpdate={(t) => setCurrentTime(t)}
        />
      </div>

      {/* Chord timeline, synced to audio */}
      <ChordTimeline
        chords={analysis?.chord_labels ?? transcription.chord_times}
        currentTime={currentTime}
      />

      {/* Tab */}
      <TabDisplay tab={transcription.ascii_tab} />

      {/* Analysis */}
      <AnalysisPanel analysis={analysis} />

      {/* Export */}
      <ExportButtons
        jobId={jobId}
        midiUrl={transcription.midi_url}
      />

      {/* Footer branding */}
      <p className="pb-4 text-center text-xs text-zinc-800">
        Made with Fretly, AI guitar transcription
      </p>
    </div>
  )
}
