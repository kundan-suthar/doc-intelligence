import { ArrowUp, Plus, Square } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import * as api from '../lib/api'
import type { ChatMessage, Citation, Conversation, Doc } from '../lib/types'
import { Answer } from './Answer'

const MAX_QUESTION_LENGTH = 4000

interface Props {
  doc: Doc
  chatId: string | null
  chatTitle: string | undefined
  onNewChat: () => void
  /** Called with whether the new chat is still the one on screen. */
  onChatStarted: (chat: Conversation, stillOpen: boolean) => void
  onChatChanged: () => void
  onOpenCitation: (citation: Citation) => void
}

export function ChatPanel({
  doc,
  chatId,
  chatTitle,
  onNewChat,
  onChatStarted,
  onChatChanged,
  onOpenCitation,
}: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [question, setQuestion] = useState('')
  const [running, setRunning] = useState<AbortController | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const followAnswer = useRef(true)
  const composer = useRef<HTMLTextAreaElement>(null)
  const active = useRef<AbortController | null>(null)

  /** Counts loads, so a slow reply can't overwrite a newer choice. */
  const latestLoad = useRef(0)

  /** The chat on screen: null for a new one, undefined before the first load. */
  const shown = useRef<string | null | undefined>(undefined)

  const load = useCallback(async (id: string | null) => {
    const current = ++latestLoad.current
    shown.current = id
    active.current?.abort()
    active.current = null
    setRunning(null)
    setMessages([])
    setLoadError(null)
    setLoading(id !== null)
    if (id === null) return
    try {
      const loaded = await api.listMessages(id)
      if (current !== latestLoad.current) return
      followAnswer.current = true
      setMessages(loaded)
    } catch (cause) {
      if (current === latestLoad.current) setLoadError((cause as Error).message)
    } finally {
      if (current === latestLoad.current) setLoading(false)
    }
  }, [])

  // A chat started here is already on screen when its id arrives.
  useEffect(() => {
    if (chatId !== shown.current) void load(chatId)
  }, [chatId, load])
  useEffect(
    () => () => {
      latestLoad.current++
      shown.current = undefined
      active.current?.abort()
    },
    [],
  )
  useEffect(() => {
    if (followAnswer.current) scroller.current!.scrollTop = scroller.current!.scrollHeight
  }, [messages])
  useEffect(() => {
    const box = composer.current!
    box.style.height = 'auto'
    box.style.height = `${box.scrollHeight}px`
  }, [question])

  function updateAnswer(id: string, change: (message: ChatMessage) => Partial<ChatMessage>) {
    setMessages((current) =>
      current.map((message) => (message.id === id ? { ...message, ...change(message) } : message)),
    )
  }

  async function ask(text: string) {
    const query = text.trim()
    if (!query || active.current || loading || loadError) return
    const controller = new AbortController()
    active.current = controller
    setRunning(controller)
    setQuestion('')
    followAnswer.current = true

    const answerId = crypto.randomUUID()
    const base = { citations: [], text: '' }
    setMessages((current) => [
      ...current,
      { ...base, id: crypto.randomUUID(), role: 'user', text: query, state: 'done' },
      { ...base, id: answerId, role: 'assistant', state: 'streaming' },
    ])

    try {
      let askedIn = shown.current
      if (!askedIn) {
        const started = await api.startConversation(doc.id, query)
        askedIn = started.id
        const stillOpen = active.current === controller
        if (stillOpen) shown.current = askedIn
        onChatStarted(started, stillOpen)
      }
      controller.signal.throwIfAborted()

      let finished = false
      for await (const event of api.converse(askedIn, query, controller.signal)) {
        if (event.type === 'token') {
          updateAnswer(answerId, (message) => ({ text: message.text + event.delta }))
        } else if (event.type === 'citation') {
          const citation = {
            sourceId: event.source_id,
            page: event.page_number,
            text: event.text,
          }
          updateAnswer(answerId, (message) => ({ citations: [...message.citations, citation] }))
        } else if (event.type === 'message_complete') {
          finished = true
          updateAnswer(answerId, () => ({
            state: 'done',
            note:
              event.finish_reason === 'length'
                ? 'This answer reached the length limit and was cut short.'
                : undefined,
          }))
        } else if (event.type === 'error') {
          throw new Error(event.message)
        }
      }
      if (!finished) throw new Error('The connection closed before the answer finished.')
    } catch (cause) {
      if (controller.signal.aborted) {
        updateAnswer(answerId, () => ({ state: 'stopped', note: 'You stopped this answer.' }))
      } else {
        const missing = cause instanceof api.ApiError && cause.status === 404
        if (missing) shown.current = null
        const note = missing
          ? 'The server no longer has this chat. Ask again to start a new one.'
          : (cause as Error).message
        updateAnswer(answerId, () => ({ state: 'error', note }))
      }
    } finally {
      // Another chat may have been opened, and even asked something, meanwhile.
      if (active.current === controller) {
        active.current = null
        setRunning(null)
      }
      onChatChanged()
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void ask(question)
  }

  const last = messages.at(-1)
  const lastQuestion = messages.at(-2)
  const canRetry = !running && last?.role === 'assistant' && last.state !== 'done' && lastQuestion?.role === 'user'

  return (
    <>
      <header>
        <h2 title={chatTitle}>{chatTitle ?? 'New chat'}</h2>
        <button
          type="button"
          className="button small"
          disabled={chatId === null && messages.length === 0}
          onClick={() => {
            // After a failed start there is no chat to leave, only messages.
            if (chatId === null) void load(null)
            else onNewChat()
            composer.current!.focus()
          }}
        >
          <Plus size={14} /> New chat
        </button>
      </header>
      <div
        className="messages"
        ref={scroller}
        onScroll={(event) => {
          const { scrollHeight, scrollTop, clientHeight } = event.currentTarget
          followAnswer.current = scrollHeight - scrollTop - clientHeight < 60
        }}
      >
        <div className="synopsis">
          <h3>Summary</h3>
          <p>{doc.synopsis}</p>
        </div>
        {loadError && (
          <div className="load-error">
            <p className="error" role="alert">
              {loadError}
            </p>
            <button
              type="button"
              className="button small"
              onClick={() => void load(chatId)}
            >
              Try again
            </button>
          </div>
        )}
        {loading && messages.length === 0 && (
          <p className="thinking" role="status">
            Loading chat…
          </p>
        )}
        {!loading && !loadError && messages.length === 0 && doc.faqs.length > 0 && (
          <div className="suggestions">
            <h3>Try asking</h3>
            {doc.faqs.map((faq) => (
              <button key={faq} type="button" onClick={() => ask(faq)}>
                {faq}
              </button>
            ))}
          </div>
        )}
        {messages.map((message) =>
          message.role === 'user' ? (
            <p key={message.id} className="bubble">
              {message.text}
            </p>
          ) : (
            <div key={message.id} aria-busy={message.state === 'streaming'}>
              {message.text ? (
                <Answer message={message} onOpenCitation={onOpenCitation} />
              ) : (
                message.state === 'streaming' && (
                  <p className="thinking" role="status">
                    Searching the PDF…
                  </p>
                )
              )}
              {message.note && (
                <p className={message.state === 'error' ? 'error' : 'note'} role="status">
                  {message.note}
                </p>
              )}
            </div>
          ),
        )}
        {canRetry && (
          <button type="button" className="button small" onClick={() => ask(lastQuestion.text)}>
            Ask again
          </button>
        )}
      </div>
      <form className="composer" onSubmit={submit}>
        <textarea
          ref={composer}
          rows={1}
          value={question}
          maxLength={MAX_QUESTION_LENGTH}
          placeholder="Ask about this PDF"
          aria-label="Ask about this PDF"
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing)
              submit(event)
          }}
        />
        {running ? (
          <button
            type="button"
            className="send"
            aria-label="Stop answering"
            onClick={() => running.abort()}
          >
            <Square size={14} fill="currentColor" />
          </button>
        ) : (
          <button className="send" aria-label="Send" disabled={!question.trim() || loading || loadError !== null}>
            <ArrowUp size={18} />
          </button>
        )}
      </form>
    </>
  )
}
