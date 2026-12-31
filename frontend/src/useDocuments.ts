import { useCallback, useEffect, useState } from 'react'
import * as api from './lib/api'
import type { Doc } from './lib/types'

const POLL_INTERVAL_MS = 3000

export const isPreparing = (doc: Doc) => doc.status !== 'available' && doc.status !== 'failed'

/** The signed-in user's documents, kept up to date while any is processing. */
export function useDocuments(userId: string | null) {
  const [docs, setDocs] = useState<Doc[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    if (!userId) return
    try {
      setDocs(await api.listDocuments())
      setError(null)
    } catch (cause) {
      setError((cause as Error).message)
    }
  }, [userId])

  useEffect(() => {
    setDocs(null)
    setError(null)
    void refresh()
  }, [refresh])

  useEffect(() => {
    if (!docs?.some(isPreparing)) return
    let cancelled = false
    const timer = setTimeout(async () => {
      // On a failed poll, keep the same list but still schedule the next one.
      const next = await api.listDocuments().catch(() => [...docs])
      if (!cancelled) setDocs(next)
    }, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [docs])

  const upload = useCallback(
    async (file: File) => {
      const id = await api.uploadPdf(file)
      await refresh()
      return id
    },
    [refresh],
  )

  const remove = useCallback(async (id: string) => {
    await api.deleteDocument(id)
    setDocs((current) => (current ?? []).filter((doc) => doc.id !== id))
  }, [])

  return { docs, error, refresh, upload, remove }
}
