/**
 * Renders the ASCII guitar tab with string color-coding.
 *
 * Props:
 *   tab – string, the full ASCII tab from the backend
 */
export default function TabDisplay({ tab }) {
  if (!tab) {
    return (
      <div className="card flex items-center justify-center py-12 text-zinc-600">
        No tab data available.
      </div>
    )
  }

  // Color each of the 6 strings differently
  const STRING_COLORS = {
    'e|': 'text-red-400',
    'B|': 'text-orange-400',
    'G|': 'text-yellow-400',
    'D|': 'text-green-400',
    'A|': 'text-blue-400',
    'E|': 'text-violet-400',
  }

  const coloredLines = tab.split('\n').map((line, i) => {
    const prefix = line.slice(0, 2)
    const color  = STRING_COLORS[prefix]
    if (color) {
      return (
        <div key={i} className={`${color}`}>
          <span className="font-bold">{prefix}</span>
          <span className="text-zinc-300">{line.slice(2)}</span>
        </div>
      )
    }
    return <div key={i} className="text-zinc-600">{line || '\u00A0'}</div>
  })

  return (
    <div className="tab-display card overflow-x-auto">
      <h3 className="mb-4 text-sm font-semibold uppercase tracking-wider text-zinc-500">
        Guitar Tab
      </h3>
      <pre className="text-sm leading-relaxed">{coloredLines}</pre>
    </div>
  )
}
