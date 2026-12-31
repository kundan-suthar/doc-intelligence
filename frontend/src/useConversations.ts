import { useCallback, useEffect, useRef, useState } from 'react'
import * as api from './lib/api'
import type { Conversation } from './lib/types'

/** The signed-in user's past chats about all their documents, latest first. */
export function useConversations(userId: string | null) {
  const [conversations, setConversations] = useState<Conversation[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  /** Counts loads, so a slow reply can't overwrite a newer list or another user's. */
  const latestLoad = useRef(0)

  const refresh = useCallback(async () => {
    const load = ++latestLoad.current
    if (!userId) return
    try {
      const list = await api.listConversations()
      if (load !== latestLoad.current) return
      setConversations(list)
      setError(null)
    } catch (cause) {
      if (load === latestLoad.current) setError((cause as Error).message)
    }
  }, [userId])

  useEffect(() => {
    setConversations(null)
    setError(null)
    void refresh()
  }, [refresh])

  const add = useCallback((conversation: Conversation) => {
    latestLoad.current++
    setConversations((current) => [conversation, ...(current ?? [])])
  }, [])

  const remove = useCallback(async (id: string) => {
    await api.deleteConversation(id)
    latestLoad.current++
    setConversations((current) => current?.filter((chat) => chat.id !== id) ?? null)
  }, [])

  /** The backend deletes a document's chats together with it. */
  const forgetDocument = useCallback((documentId: string) => {
    latestLoad.current++
    setConversations(
      (current) => current?.filter((chat) => chat.documentId !== documentId) ?? null,
    )
  }, [])

  return { conversations, error, refresh, add, remove, forgetDocument }
}
