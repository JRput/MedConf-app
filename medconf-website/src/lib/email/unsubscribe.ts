// Unsubscribe link handling (UX Brief C, C8). Pure validation + the RPC call,
// so the route and pages stay thin and the checks are testable.

import { SITE_NAME } from '@/lib/site'

export const UNSUBSCRIBE_KINDS = ['digest', 'reminders', 'all'] as const
export type UnsubscribeKind = (typeof UNSUBSCRIBE_KINDS)[number]

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export const KIND_LABEL: Record<UnsubscribeKind, string> = {
  digest: 'the weekly digest',
  reminders: 'reminder emails',
  all: `all ${SITE_NAME} emails`,
}

export const INVALID_LINK_MESSAGE = 'This link is no longer valid — manage emails in Settings.'

export function isUuid(v: unknown): v is string {
  return typeof v === 'string' && UUID_RE.test(v)
}

export function isKind(v: unknown): v is UnsubscribeKind {
  return typeof v === 'string' && (UNSUBSCRIBE_KINDS as readonly string[]).includes(v)
}

/** Validates both query values; null when either is bad (nothing is called). */
export function parseUnsubscribe(t: unknown, k: unknown): { token: string; kind: UnsubscribeKind } | null {
  return isUuid(t) && isKind(k) ? { token: t, kind: k } : null
}

/** A one-click POST (RFC 8058) carries `List-Unsubscribe=One-Click` in its body. */
export function isOneClickBody(body: string): boolean {
  return new URLSearchParams(body).get('List-Unsubscribe') === 'One-Click'
}

type RpcClient = {
  rpc: (fn: string, args: Record<string, unknown>) => PromiseLike<{ data: unknown; error: unknown }>
}

/** true only when the database answered 'ok'; invalid tokens and errors are the same `false`. */
export async function callUnsubscribe(client: RpcClient, token: string, kind: UnsubscribeKind): Promise<boolean> {
  try {
    const { data, error } = await client.rpc('email_unsubscribe', { p_token: token, p_kind: kind })
    return !error && data === 'ok'
  } catch {
    return false
  }
}
