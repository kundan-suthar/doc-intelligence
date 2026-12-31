import { readEvents } from './sse'
import type { ChatEvent, ChatMessage, Conversation, Doc, User } from './types'

const BASE = '/api'
const TOKEN_KEY = 'pdfchat:token'
const MAX_TITLE_LENGTH = 80

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

let token = localStorage.getItem(TOKEN_KEY)
let onSessionExpired = () => {}

export const hasToken = () => token !== null

export function setToken(value: string | null) {
  token = value
  if (value) localStorage.setItem(TOKEN_KEY, value)
  else localStorage.removeItem(TOKEN_KEY)
}

export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler
}

/** FastAPI sends `detail` as a string, or as a list for validation errors. */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') return detail[0].msg
  if (status === 502 || status === 503 || status === 504)
    return 'The server is not responding. Try again in a moment.'
  return 'Something went wrong on the server. Try again.'
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const sentToken = token
  const headers = new Headers(init.headers)
  if (sentToken) headers.set('Authorization', `Bearer ${sentToken}`)

  let response: Response
  try {
    response = await fetch(BASE + path, { ...init, headers })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'Could not reach the server. Check your connection.')
  }
  if (response.ok) return response

  const body = await response.json().catch(() => null)
  if (response.status === 401 && sentToken) {
    // Ignore late replies to a token that has since been replaced.
    if (sentToken === token) onSessionExpired()
    throw new ApiError(401, 'Your session has expired. Sign in again.')
  }
  throw new ApiError(response.status, errorMessage(response.status, body))
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  return (await request(path, init)).json() as Promise<T>
}

const postJson = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
  signal,
})

export async function signIn(email: string, password: string): Promise<User> {
  const result = await json<{ access_token: string }>('/auth/login', {
    method: 'POST',
    body: new URLSearchParams({ username: email, password }),
  })
  setToken(result.access_token)
  return getMe()
}

export const register = (email: string, password: string) =>
  json<User>('/auth/register', postJson({ email, password }))

export const getMe = () => json<User>('/users/me')

/** The user's documents, newest first. */
export async function listDocuments(): Promise<Doc[]> {
  const items = await json<(Omit<Doc, 'name'> & { filename: string })[]>('/documents/all')
  return items.map(({ id, filename, status, synopsis, faqs }) => ({
    id,
    name: filename.replace(/\.pdf$/i, ''),
    status,
    synopsis,
    faqs,
  }))
}

export async function getPdfFile(id: string, signal: AbortSignal): Promise<Blob> {
  return (await request(`/documents/${id}/file`, { signal })).blob()
}

/** Upload a PDF and return its id. */
export async function uploadPdf(file: File): Promise<string> {
  const form = new FormData()
  form.append('file', file)
  return (await json<{ id: string }>('/documents/', { method: 'POST', body: form })).id
}

export const deleteDocument = (id: string) => request(`/documents/${id}`, { method: 'DELETE' })

interface SavedConversation {
  id: string
  title: string | null
}

const toConversation = (saved: SavedConversation, documentId: string): Conversation => ({
  id: saved.id,
  title: saved.title ?? 'Untitled chat',
  documentId,
})

export async function startConversation(documentId: string, title: string) {
  const body = { document_id: documentId, title: title.slice(0, MAX_TITLE_LENGTH) }
  return toConversation(await json<SavedConversation>('/chat/start', postJson(body)), documentId)
}

/** All the user's past conversations, latest first. */
export async function listConversations(): Promise<Conversation[]> {
  const items = await json<(SavedConversation & { document_id: string })[]>('/chat/conversations')
  return items.map((item) => toConversation(item, item.document_id))
}

export async function deleteConversation(id: string): Promise<void> {
  try {
    await request(`/chat/conversations/${id}`, { method: 'DELETE' })
  } catch (error) {
    // Already deleted, for example in another tab.
    if (!(error instanceof ApiError && error.status === 404)) throw error
  }
}

export interface SavedMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  status: 'pending' | 'streaming' | 'completed' | 'failed'
  citations: { source_id: string | null; page_number: number | null; text: string }[]
}

export const toChatMessage = (message: SavedMessage): ChatMessage => ({
  id: message.id,
  role: message.role,
  text: message.content,
  citations: message.citations.flatMap(({ source_id, page_number, text }) =>
    source_id ? [{ sourceId: source_id, page: page_number, text }] : [],
  ),
  ...(message.status === 'completed'
    ? { state: 'done' }
    : { state: 'stopped', note: 'This answer was not finished.' }),
})

export async function listMessages(conversationId: string): Promise<ChatMessage[]> {
  const path = `/chat/conversations/${conversationId}/messages`
  return (await json<SavedMessage[]>(path)).map(toChatMessage)
}

export async function* converse(
  conversationId: string,
  query: string,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await request(
    '/chat/converse',
    postJson({ conversation_id: conversationId, query }, signal),
  )
  if (response.body) yield* readEvents(response.body)
}
