const DIFFICULTY_LABEL = ['', 'Beginner', 'Beginner', 'Beginner',
  'Intermediate', 'Intermediate', 'Intermediate',
  'Advanced', 'Advanced', 'Advanced', 'Expert']

const DIFFICULTY_COLOR = {
  Beginner:     'bg-green-500/15 text-green-400 border-green-500/30',
  Intermediate: 'bg-yellow-500/15 text-yellow-400 border-yellow-500/30',
  Advanced:     'bg-orange-500/15 text-orange-400 border-orange-500/30',
  Expert:       'bg-red-500/15 text-red-400 border-red-500/30',
}

const SOURCE_BADGE = {
  cnn:    { label: 'Our CNN Model', color: 'bg-violet-500/15 text-violet-400 border-violet-500/30' },
  gemini: { label: 'Gemini AI',    color: 'bg-blue-500/15 text-blue-400 border-blue-500/30' },
  midi:   { label: 'MIDI-derived', color: 'bg-zinc-500/15 text-zinc-400 border-zinc-500/30' },
}

/**
 * Props:
 *   analysis – { key, difficulty, difficulty_reason, practice_tips, chord_source }
 */
export default function AnalysisPanel({ analysis }) {
  if (!analysis) return null

  const diff       = analysis.difficulty ?? 5
  const diffLabel  = DIFFICULTY_LABEL[diff] ?? 'Intermediate'
  const diffColor  = DIFFICULTY_COLOR[diffLabel]
  const source     = SOURCE_BADGE[analysis.chord_source] ?? SOURCE_BADGE.gemini
  const tips       = analysis.practice_tips ?? []

  return (
    <div className="card space-y-5 animate-slide-up">
      <h3 className="text-sm font-semibold uppercase tracking-wider text-zinc-500">
        AI Analysis
      </h3>

      {/* Key + Difficulty row */}
      <div className="flex flex-wrap gap-4">
        {/* Key */}
        <div className="flex-1 min-w-[140px] rounded-xl border border-zinc-700 bg-zinc-800/50 p-4">
          <p className="text-xs text-zinc-500 mb-1">Musical Key</p>
          <p className="text-2xl font-bold text-zinc-100">{analysis.key ?? 'N/A'}</p>
        </div>

        {/* Difficulty */}
        <div className="flex-1 min-w-[140px] rounded-xl border border-zinc-700 bg-zinc-800/50 p-4">
          <p className="text-xs text-zinc-500 mb-1">Difficulty</p>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-zinc-100">{diff}</span>
            <span className="text-sm text-zinc-500">/10</span>
          </div>
          <DifficultyBar value={diff} />
        </div>

        {/* Difficulty badge */}
        <div className="flex-1 min-w-[140px] rounded-xl border border-zinc-700 bg-zinc-800/50 p-4 flex flex-col justify-between">
          <p className="text-xs text-zinc-500 mb-2">Level</p>
          <span className={`badge border w-fit ${diffColor} text-sm px-3 py-1`}>
            {diffLabel}
          </span>
          {analysis.difficulty_reason && (
            <p className="mt-2 text-xs text-zinc-500 leading-relaxed">
              {analysis.difficulty_reason}
            </p>
          )}
        </div>
      </div>

      {/* Chord source */}
      <div className="flex items-center gap-2">
        <span className="text-xs text-zinc-600">Chords detected by:</span>
        <span className={`badge border text-xs ${source.color}`}>{source.label}</span>
      </div>

      {/* Practice tips */}
      {tips.length > 0 && (
        <div>
          <p className="mb-3 text-sm font-medium text-zinc-300">Practice Tips</p>
          <ul className="space-y-2">
            {tips.map((tip, i) => (
              <li key={i} className="flex items-start gap-3 text-sm text-zinc-400">
                <span className="mt-0.5 flex-shrink-0 text-orange-500">→</span>
                {tip}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function DifficultyBar({ value }) {
  const pct = (value / 10) * 100
  const color = value <= 3 ? '#22c55e' : value <= 6 ? '#eab308' : value <= 9 ? '#f97316' : '#ef4444'
  return (
    <div className="mt-2 h-1.5 w-full rounded-full bg-zinc-700">
      <div
        className="h-1.5 rounded-full transition-all duration-500"
        style={{ width: `${pct}%`, backgroundColor: color }}
      />
    </div>
  )
}
