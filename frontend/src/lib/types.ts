export type DocStatus = 'pending_upload' | 'queued' | 'processing' | 'available' | 'failed'

export interface User {
  id: string
  email: string
}

export interface Doc {
  id: string
  name: string
  status: DocStatus
  synopsis: string
  faqs: string[]
}

export interface Citation {
  sourceId: string
  page: number | null
  /** The passage of the PDF the answer relied on. */
  text: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  citations: Citation[]
  state: 'streaming' | 'done' | 'stopped' | 'error'
  /** Shown under the message, e.g. why it failed or was cut short. */
  note?: string
}

export interface Conversation {
  id: string
  title: string
  documentId: string
}

export type ChatEvent =
  | { type: 'message_start'; message_id: string }
  | { type: 'token'; delta: string }
  | { type: 'citation'; source_id: string; page_number: number | null; text: string }
  | { type: 'message_complete'; finish_reason: 'stop' | 'length' }
  | { type: 'error'; message: string; retryable: boolean }
