/// <reference types="node" />
// The folders' dependency direction (docs/ANDROID_APP.md section 5.1), checked on every test run:
// - screens get data only through store/, never api/ (and nobody but api/client.ts calls fetch);
// - store/ is the only door to api/, offline/ and native/;
// - flow/ does no I/O: it imports no api/, store/ (but its types), offline/ or native/;
// - testing/ (software passkeys and the like) is for tests only: no app code imports it.
// ESLint's no-restricted-imports says the same in the editor (eslint.config.js).
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const SRC = resolve(__dirname)

function files(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? files(join(dir, e.name)) : /\.tsx?$/.test(e.name) && !e.name.endsWith('.d.ts') ? [join(dir, e.name)] : [])
}

const SOURCES = files(SRC).filter((f) => !/\.test\.tsx?$/.test(f))

/** Each relative import of a file, as a path under src/ (e.g. 'store/meeting'). */
function imports(file: string): string[] {
  const text = readFileSync(file, 'utf8')
  return [...text.matchAll(/(?:from|import)\s+'(\.[^']+)'/g)].map(([, spec]) =>
    relative(SRC, resolve(file, '..', spec)).replace(/\.tsx?$/, ''))
}

const top = (path: string) => path.split('/')[0]
const inFolder = (folder: string) => SOURCES.filter((f) => top(relative(SRC, f)) === folder)

function breaking(folder: string, allowed: (target: string) => boolean): string[] {
  return inFolder(folder).flatMap((f) =>
    imports(f).filter((target) => !allowed(target)).map((target) => `${relative(SRC, f)} -> ${target}`))
}

describe('the folders depend one way', () => {
  it('only api/client.ts calls fetch', () => {
    const callers = SOURCES.filter((f) => /\bfetch\(/.test(readFileSync(f, 'utf8'))).map((f) => relative(SRC, f))
    expect(callers).toEqual(['api/client.ts'])
  })

  it('screens use store, flow, components, voice, i18n and design only', () => {
    const ok = new Set(['screens', 'store', 'flow', 'components', 'voice', 'i18n', 'design'])
    expect(breaking('screens', (t) => ok.has(top(t)))).toEqual([])
  })

  it('flow does no I/O', () => {
    expect(breaking('flow', (t) => !['api', 'offline', 'native'].includes(top(t)) && (top(t) !== 'store' || t === 'store/types'))).toEqual([])
  })

  it('nothing but store reaches the server, the offline log or the phone', () => {
    const doors = ['api', 'offline', 'native']
    const others = SOURCES.filter((f) => !['store', 'testing', ...doors].includes(top(relative(SRC, f))))
    const reaching = others.flatMap((f) => imports(f).filter((t) => doors.includes(top(t))).map((t) => `${relative(SRC, f)} -> ${t}`))
    expect(reaching).toEqual([])
  })

  it('only tests import testing/', () => {
    const reaching = SOURCES.flatMap((f) => imports(f).filter((t) => top(t) === 'testing' && top(relative(SRC, f)) !== 'testing')
      .map((t) => `${relative(SRC, f)} -> ${t}`))
    expect(reaching).toEqual([])
  })
})
