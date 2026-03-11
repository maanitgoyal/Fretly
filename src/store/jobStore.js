import { create } from 'zustand'

/**
 * Global job state.
 *
 * Fields mirror the backend job object, plus UI state:
 *   step: 'idle' | 'uploading' | 'processing' | 'stems_ready'
 *       | 'transcribing' | 'complete' | 'error'
 */
const useJobStore = create((set, get) => ({
  // ── State ────────────────────────────────────────────────────────────────
  jobId:          null,
  step:           'idle',      // UI step
  backendStatus:  null,        // raw status string from backend
  title:          null,        // track title
  duration:       0,
  stems:          null,        // { vocals, drums, bass, guitar } each { url, waveform, local_path }
  chosenStem:     'guitar',
  transcription:  null,        // { midi_url, ascii_tab, note_events, chord_times }
  analysis:       null,        // { key, difficulty, chord_labels, practice_tips, chord_source }
  error:          null,
  progress:       0,           // 0-100
  progressLabel:  '',

  // ── Actions ──────────────────────────────────────────────────────────────

  setJobStarted(jobId, title) {
    set({ jobId, title, step: 'processing', error: null,
          stems: null, transcription: null, analysis: null })
  },

  setUploading() {
    set({ step: 'uploading', error: null })
  },

  syncFromBackend(job) {
    const updates = { backendStatus: job.status }

    if (job.progress != null) updates.progress = job.progress
    if (job.progress_label != null) updates.progressLabel = job.progress_label
    if (job.audio?.title)    updates.title    = job.audio.title
    if (job.stems?.duration) updates.duration  = job.stems.duration
    if (job.stems?.stems)    updates.stems     = job.stems.stems
    if (job.transcription)   updates.transcription = job.transcription
    if (job.analysis)        updates.analysis  = job.analysis

    // Map backend status → UI step
    const { step } = get()
    if (job.status === 'failed') {
      updates.step  = 'error'
      updates.error = job.error ?? 'Something went wrong.'
    } else if (job.status === 'complete') {
      updates.step = 'complete'
    } else if (job.status === 'pending' && job.stems?.stems && step === 'processing') {
      updates.step = 'stems_ready'
    } else if (['transcribing', 'analyzing'].includes(job.status)) {
      updates.step = 'transcribing'
    }

    set(updates)
  },

  setChosenStem(stem) {
    set({ chosenStem: stem })
  },

  setTranscribing() {
    set({ step: 'transcribing', transcription: null, analysis: null })
  },

  setError(msg) {
    set({ step: 'error', error: msg })
  },

  reset() {
    set({
      jobId: null, step: 'idle', backendStatus: null,
      title: null, duration: 0, stems: null, chosenStem: 'guitar',
      transcription: null, analysis: null, error: null,
      progress: 0, progressLabel: '',
    })
  },
}))

export default useJobStore
