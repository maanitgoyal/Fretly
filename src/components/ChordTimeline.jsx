import { useEffect, useRef } from 'react'

/**
 * Horizontal scrollable chord timeline.
 * The currently-playing chord is highlighted and auto-scrolled into view.
 *
 * Props:
 *   chords      – [{ time, end_time?, chord | chord_name, confidence? }]
 *   currentTime – number, seconds (from WaveformPlayer callback)
 */
export default function ChordTimeline({ chords, currentTime = 0 }) {
  const containerRef = useRef(null)
  const activeRef    = useRef(null)

  if (!chords?.length) return null

  // Normalise field names (CNN uses 'chord', Gemini uses 'chord_name')
  const items = chords.map(c => ({
    time:       c.time ?? 0,
    endTime:    c.end_time ?? c.endTime ?? null,
    name:       c.chord ?? c.chord_name ?? '?',
    confidence: c.confidence ?? null,
  }))

  // Find active chord index
  const activeIdx = items.reduce((best, item, i) => {
    if (item.time <= currentTime) return i
    return best
  }, 0)

  // Auto-scroll active chord into view
  useEffect(() => {
    activeRef.current?.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' })
  }, [activeIdx])

  return (
    <div className="card">
      <h3 className="mb-4 text-sm font-semibold uppercase tracking-wider text-zinc-500">
        Chord Timeline
      </h3>
      <div
        ref={containerRef}
        className="flex gap-2 overflow-x-auto pb-2"
        style={{ scrollbarWidth: 'thin' }}
      >
        {items.map((item, i) => {
          const isActive = i === activeIdx
          return (
            <div
              key={i}
              ref={isActive ? activeRef : null}
              className={`flex-shrink-0 rounded-xl border px-4 py-3 text-center
                transition-all duration-200 min-w-[72px]
                ${isActive
                  ? 'border-orange-500 bg-orange-500/10 shadow-lg shadow-orange-500/10'
                  : 'border-zinc-700 bg-zinc-800/50 hover:border-zinc-600'
                }`}
            >
              <p className={`text-sm font-bold tracking-wide ${isActive ? 'text-orange-400' : 'text-zinc-200'}`}>
                {formatChordName(item.name)}
              </p>
              <p className="mt-1 text-xs text-zinc-600 tabular-nums">
                {formatTime(item.time)}
              </p>
              {item.confidence != null && (
                <p className="mt-0.5 text-xs text-zinc-700">
                  {Math.round(item.confidence * 100)}%
                </p>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

// "C:maj" -> "C" / "C:min" -> "Cm" / "N" -> "?"
function formatChordName(raw) {
  if (!raw || raw === 'N') return '?'
  if (raw.endsWith(':maj')) return raw.replace(':maj', '')
  if (raw.endsWith(':min')) return raw.replace(':min', 'm')
  if (raw.endsWith(':7'))   return raw.replace(':7', '7')
  return raw
}

function formatTime(s) {
  const m = Math.floor(s / 60)
  const sec = String(Math.floor(s % 60)).padStart(2, '0')
  return `${m}:${sec}`
}
