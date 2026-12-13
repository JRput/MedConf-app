// Guard (production incident 2026-12-13, digest 1472533006): a SERVER component (a file under src/app without 'use client')
// must never import a plain function from a 'use client' module - calling it on the server throws at render time
// ("Attempted to call showAttendControl() from the server but showAttendControl is on the client"). Components
// (PascalCase) and types may cross the boundary; lower-case value imports may not.
import { describe, it, expect } from 'vitest'
import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs'
import { join, resolve, dirname } from 'node:path'

const SRC = resolve(__dirname, '../..')
const APP = join(SRC, 'app')

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) { if (name !== '__tests__') walk(p, out) }
    else if (/\.(tsx?|jsx?)$/.test(name)) out.push(p)
  }
  return out
}

const isClient = (src: string) => /^\s*(?:\/\/[^\n]*\n|\/\*[\s\S]*?\*\/\s*)*\s*['"]use client['"]/.test(src)

function resolveImport(from: string, spec: string): string | null {
  let base: string
  if (spec.startsWith('@/')) base = join(SRC, spec.slice(2))
  else if (spec.startsWith('.')) base = resolve(dirname(from), spec)
  else return null
  for (const c of [base, `${base}.ts`, `${base}.tsx`, join(base, 'index.ts'), join(base, 'index.tsx')]) {
    if (existsSync(c) && statSync(c).isFile()) return c
  }
  return null
}

describe('server components never call functions from client modules', () => {
  it('src/app server files import only components (PascalCase) or types from "use client" modules', () => {
    const bad: string[] = []
    for (const file of walk(APP)) {
      const src = readFileSync(file, 'utf8')
      if (isClient(src)) continue
      for (const m of src.matchAll(/import\s+(?!type\b)\{([^}]*)\}\s+from\s+['"]([^'"]+)['"]/g)) {
        const target = resolveImport(file, m[2])
        if (!target || !isClient(readFileSync(target, 'utf8'))) continue
        const names = m[1].split(',').map((n) => n.trim()).filter(Boolean)
          .filter((n) => !n.startsWith('type '))
          .map((n) => n.split(/\s+as\s+/)[0].trim())
        for (const n of names) if (/^[a-z]/.test(n)) bad.push(`${file.replace(SRC, 'src')}: ${n} from ${m[2]}`)
      }
    }
    expect(bad).toEqual([])
  })
})
