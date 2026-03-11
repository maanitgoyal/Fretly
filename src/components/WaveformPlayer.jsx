import { useEffect, useRef, useState, useCallback } from 'react'

const BAR_GAP = 1

/**
 * Canvas waveform visualiser + HTML audio player.
 *
 * Props:
 *   peaks      – float[] from backend (200 values, 0–1)
 *   audioUrl   – Cloudinary URL for the stem
 *   onTimeUpdate(currentTime, duration) – optional callback
 *   compact    – smaller height for stem cards
 */
export default function WaveformPlayer({ peaks, audioUrl, onTimeUpdate, compact = false }) {
  const canvasRef = useRef(null)
  const audioRef  = useRef(null)
  const rafRef    = useRef(null)

  const [playing,     setPlaying]     = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration,    setDuration]    = useState(0)

  const height = compact ? 48 : 72

  // ── Draw waveform ──────────────────────────────────────────────────────
  const draw = useCallback(() => {
    const canvas = canvasRef.current
    if (!canvas || !peaks?.length) return

    const dpr = window.devicePixelRatio || 1
    const W   = canvas.clientWidth
    const H   = canvas.clientHeight
    canvas.width  = W * dpr
    canvas.height = H * dpr

    const ctx = canvas.getContext('2d')
    ctx.scale(dpr, dpr)
    ctx.clearRect(0, 0, W, H)

    const barW      = (W - (peaks.length - 1) * BAR_GAP) / peaks.length
    const progress  = duration > 0 ? currentTime / duration : 0
    const playedX   = progress * W

    peaks.forEach((peak, i) => {
      const x    = i * (barW + BAR_GAP)
      const barH = Math.max(2, peak * H * 0.85)
      const y    = (H - barH) / 2

      ctx.fillStyle = x < playedX ? '#f97316' : '#3f3f46'
      ctx.beginPath()
      ctx.roundRect(x, y, barW, barH, 1)
      ctx.fill()
    })

    // Playhead
    if (duration > 0) {
      ctx.fillStyle = '#fb923c'
      ctx.fillRect(playedX - 1, 0, 2, H)
    }
  }, [peaks, currentTime, duration])

  useEffect(() => { draw() }, [draw])

  // Redraw on resize
  useEffect(() => {
    const ro = new ResizeObserver(() => draw())
    if (canvasRef.current) ro.observe(canvasRef.current)
    return () => ro.disconnect()
  }, [draw])

  // ── Audio event handlers ───────────────────────────────────────────────
  function onLoadedMetadata() {
    setDuration(audioRef.current.duration)
  }

  function onAudioTimeUpdate() {
    const t = audioRef.current.currentTime
    setCurrentTime(t)
    onTimeUpdate?.(t, audioRef.current.duration)
  }

  function onEnded() {
    setPlaying(false)
    setCurrentTime(0)
  }

  // ── Playback control ──────────────────────────────────────────────────
  function togglePlay() {
    const audio = audioRef.current
    if (!audio) return
    if (playing) { audio.pause() } else { audio.play() }
    setPlaying(!playing)
  }

  // Click on waveform to seek
  function onCanvasClick(e) {
    const canvas = canvasRef.current
    const audio  = audioRef.current
    if (!canvas || !audio || !duration) return
    const rect = canvas.getBoundingClientRect()
    const x    = e.clientX - rect.left
    audio.currentTime = (x / rect.width) * duration
  }

  const fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`

  return (
    <div className="flex items-center gap-3 w-full">
      {/* Play/pause button */}
      <button
        onClick={togglePlay}
        disabled={!audioUrl}
        className="flex-shrink-0 flex h-9 w-9 items-center justify-center rounded-full
                   bg-orange-500 text-white transition hover:bg-orange-400 active:scale-95
                   disabled:opacity-30 disabled:cursor-not-allowed"
        aria-label={playing ? 'Pause' : 'Play'}
      >
        {playing ? <PauseIcon /> : <PlayIcon />}
      </button>

      {/* Canvas */}
      <div className="flex-1 min-w-0">
        <canvas
          ref={canvasRef}
          style={{ height }}
          className="w-full cursor-pointer rounded"
          onClick={onCanvasClick}
        />
      </div>

      {/* Time */}
      <span className="flex-shrink-0 font-mono text-xs text-zinc-500 tabular-nums">
        {fmt(currentTime)}&nbsp;/&nbsp;{fmt(duration)}
      </span>

      {/* Hidden audio element */}
      <audio
        ref={audioRef}
        src={audioUrl}
        preload="metadata"
        onLoadedMetadata={onLoadedMetadata}
        onTimeUpdate={onAudioTimeUpdate}
        onEnded={onEnded}
      />
    </div>
  )
}

function PlayIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4 translate-x-[1px]">
      <path d="M8 5v14l11-7z" />
    </svg>
  )
}

function PauseIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4">
      <path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z" />
    </svg>
  )
}
