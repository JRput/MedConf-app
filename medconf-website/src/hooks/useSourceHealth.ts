// src/hooks/useSourceHealth.ts
'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createSupabaseClient } from '@/lib/supabase'
import { parseSourceHealth, sourceHealthErrorMessage, type SourceHealthRow } from '@/lib/admin/source-health'

/**
 * Rows of the admin-only `admin_source_health()` function (Brief F §F9). The function itself enforces
 * admin access; this hook only reads it. `enabled` stops the call for non-admins.
 */
export function useSourceHealth(enabled = true) {
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [rows, setRows] = useState<SourceHealthRow[]>([])
  const [loading, setLoading] = useState(enabled)
  const [error, setError] = useState<string | null>(null)
  const requestId = useRef(0)

  const load = useCallback(async () => {
    const id = ++requestId.current
    setLoading(true)
    setError(null)
    try {
      const { data, error: rpcError } = await supabase.rpc('admin_source_health')
      if (id !== requestId.current) return
      if (rpcError) {
        setRows([])
        setError(sourceHealthErrorMessage(rpcError))
      } else {
        setRows(parseSourceHealth(data))
      }
    } catch {
      if (id !== requestId.current) return
      setRows([])
      setError(sourceHealthErrorMessage(null))
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }, [supabase])

  useEffect(() => {
    if (!enabled) return
    void load()
  }, [enabled, load])

  return { rows, loading, error, refresh: load }
}
