// A browser request for the Atlas data gives up after 20 s (F-A8 security LOW 4): a stalled connection shows the
// page's existing "could not be loaded" state instead of a loading cover that never lifts. Combined with the caller's
// own abort (unmount) when there is one: AbortSignal.any where the browser has it, a small timer-and-listener fallback
// where it does not.

export const ATLAS_FETCH_TIMEOUT_MS = 20_000

type SignalStatics = {
  timeout?: (ms: number) => AbortSignal
  any?: (signals: AbortSignal[]) => AbortSignal
}

/**
 * A signal that aborts after `ms`, or as soon as `also` aborts. `done()` clears the fallback timer and listener (call
 * it once the request has settled; harmless when the native signals were used).
 */
export function timeoutSignal(ms: number = ATLAS_FETCH_TIMEOUT_MS, also?: AbortSignal, statics: SignalStatics = AbortSignal as unknown as SignalStatics): { signal: AbortSignal; done: () => void } {
  const { timeout, any } = statics
  if (typeof timeout === 'function' && (!also || typeof any === 'function')) {
    const t = timeout.call(AbortSignal, ms)
    return { signal: also && any ? any.call(AbortSignal, [also, t]) : t, done: () => {} }
  }
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(new DOMException('The request took too long.', 'TimeoutError')), ms)
  const onAbort = () => ctrl.abort(also?.reason)
  if (also) {
    if (also.aborted) ctrl.abort(also.reason)
    else also.addEventListener('abort', onAbort, { once: true })
  }
  return {
    signal: ctrl.signal,
    done: () => {
      clearTimeout(timer)
      also?.removeEventListener('abort', onAbort)
    },
  }
}
