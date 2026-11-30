import type { Line } from '../api/types'

/** Every spoken line is also shown in large Roman Hinglish, with the Devanagari under it. */
export function SpokenLine({ line, speaking }: { line: Line | null; speaking: boolean }) {
  if (!line || (!line.show && !line.speak)) return null
  return (
    <div className={`rounded-3xl bg-white p-6 shadow-sm ring-1 ${speaking ? 'ring-2 ring-sky-400' : 'ring-stone-200'}`}>
      <p className="text-3xl font-semibold leading-snug text-stone-900 sm:text-4xl">{line.show}</p>
      {line.speak && <p lang="hi" className="mt-3 text-xl text-stone-500">{line.speak}</p>}
    </div>
  )
}
