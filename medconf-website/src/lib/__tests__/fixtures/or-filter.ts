// Test helper: evaluates the PostgREST `or=(...)` strings the For you "upcoming" operation produces
// (`col.gte.V`, `col.lt.V`, `col.is.null`, `and(...)`), so tests can run it against in-memory rows.
function splitTop(s: string): string[] {
  const out: string[] = []
  let depth = 0
  let cur = ''
  for (const ch of s) {
    if (ch === '(') depth++
    if (ch === ')') depth--
    if (ch === ',' && depth === 0) {
      out.push(cur)
      cur = ''
    } else cur += ch
  }
  if (cur) out.push(cur)
  return out
}

export function evalOr(row: Record<string, unknown>, filter: string): boolean {
  return splitTop(filter).some((term) => {
    if (term.startsWith('and(')) return splitTop(term.slice(4, -1)).every((t) => evalOr(row, t))
    const [col, op, ...rest] = term.split('.')
    const val = rest.join('.')
    const v = row[col]
    if (op === 'is') return val === 'null' && (v === null || v === undefined)
    if (typeof v !== 'string') return false
    if (op === 'gte') return v >= val
    if (op === 'lt') return v < val
    throw new Error(`evalOr does not support ${op}`)
  })
}
