import WaveformPlayer from './WaveformPlayer'

const STEM_META = {
  vocals: { label: 'Vocals',       icon: '🎤', desc: 'Lead and backing vocals' },
  drums:  { label: 'Drums',        icon: '🥁', desc: 'Kick, snare, percussion' },
  bass:   { label: 'Bass',         icon: '🎸', desc: 'Bass guitar & low-end' },
  guitar: { label: 'Guitar / Other', icon: '🎵', desc: 'Guitar, keys, synths' },
}

/**
 * Props:
 *   stem       – 'vocals' | 'drums' | 'bass' | 'guitar'
 *   stemData   – { url, waveform, local_path }
 *   selected   – bool
 *   onSelect() – callback
 */
export default function StemCard({ stem, stemData, selected, onSelect, disabled }) {
  const meta = STEM_META[stem] ?? { label: stem, icon: '🎵', desc: '' }

  return (
    <div
      className={`card transition-all duration-200
        ${disabled
          ? 'opacity-40 cursor-not-allowed'
          : selected
            ? 'cursor-pointer border-orange-500 ring-2 ring-orange-500/30'
            : 'cursor-pointer hover:border-zinc-600'
        }`}
      onClick={!disabled ? onSelect : undefined}
    >
      {/* Header */}
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-2xl" aria-hidden="true">{meta.icon}</span>
          <div>
            <p className="font-semibold text-zinc-100">{meta.label}</p>
            <p className="text-xs text-zinc-500">{meta.desc}</p>
          </div>
        </div>

        {/* Selected indicator */}
        <div className={`h-5 w-5 rounded-full border-2 flex items-center justify-center flex-shrink-0
          ${selected ? 'border-orange-500 bg-orange-500' : 'border-zinc-600'}`}>
          {selected && (
            <svg viewBox="0 0 24 24" fill="white" className="h-3 w-3">
              <path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z" />
            </svg>
          )}
        </div>
      </div>

      {/* Waveform */}
      <WaveformPlayer
        peaks={stemData?.waveform}
        audioUrl={stemData?.url}
        compact
      />
    </div>
  )
}
