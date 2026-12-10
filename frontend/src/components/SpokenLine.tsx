import { Volume2 } from 'lucide-react'
import type { Line } from '../store/types'

/** Every spoken line is also shown in large Roman Hinglish, with the Devanagari under it. */
export function SpokenLine({ line, speaking }: { line: Line | null; speaking: boolean }) {
  if (!line || (!line.show && !line.speak)) return null
  return (
    <div key={line.show} className={`relative animate-fade-up overflow-hidden rounded-3xl bg-gradient-to-br from-white to-emerald-50/60 p-6 shadow-sm ring-1 transition
      ${speaking ? 'ring-2 ring-sky-400' : 'ring-stone-200/70'}`}>
      <Volume2 className={`absolute right-5 top-5 size-6 ${speaking ? 'animate-pulse text-sky-500' : 'text-stone-300'}`} aria-hidden />
      <p className="pr-8 text-3xl font-semibold leading-snug text-stone-900 sm:text-4xl">{line.show}</p>
      {line.speak && line.speak !== line.show && <p lang="hi" className="mt-3 text-xl text-stone-500">{line.speak}</p>}
    </div>
  )
}
