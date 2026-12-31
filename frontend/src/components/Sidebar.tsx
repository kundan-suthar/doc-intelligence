import { CircleAlert, FileText, LoaderCircle, MessageSquare, Trash2 } from 'lucide-react'
import type { Conversation, Doc } from '../lib/types'
import { isPreparing } from '../useDocuments'

interface Props {
  signedIn: boolean
  docs: Doc[] | null
  error: string | null
  activeId: string | null
  chats: Conversation[] | null
  chatsError: string | null
  activeChatId: string | null
  onRetryChats: () => void
  onOpenChat: (chat: Conversation) => void
  onRetry: () => void
  onOpen: (id: string) => void
  onDelete: (doc: Doc) => void
  onDeleteChat: (chat: Conversation) => void
  onSignIn: () => void
}

function DocIcon({ doc }: { doc: Doc }) {
  if (isPreparing(doc)) return <LoaderCircle size={16} className="spin" aria-label="Preparing" />
  if (doc.status === 'failed')
    return <CircleAlert size={16} className="failed" aria-label="Failed" />
  return <FileText size={16} aria-hidden />
}

function LoadError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="sidebar-note">
      <p>{message}</p>
      <button type="button" className="button" onClick={onRetry}>
        Try again
      </button>
    </div>
  )
}

function Chats(props: Props) {
  const { docs, chats, chatsError, activeChatId, onRetryChats, onOpenChat, onDeleteChat } = props
  if (chatsError && !chats) return <LoadError message={chatsError} onRetry={onRetryChats} />
  if (!chats) return <p className="sidebar-note">Loading…</p>
  if (chats.length === 0)
    return <p className="sidebar-note">Questions you ask about a PDF will appear here.</p>
  return (
    <ul>
      {chats.map((chat) => (
        <li key={chat.id} data-active={chat.id === activeChatId || undefined}>
          <button
            type="button"
            className="doc-link"
            aria-current={chat.id === activeChatId ? 'page' : undefined}
            title={chat.title}
            onClick={() => onOpenChat(chat)}
          >
            <MessageSquare size={16} aria-hidden />
            <span>
              {chat.title}
              <small>{docs?.find((doc) => doc.id === chat.documentId)?.name}</small>
            </span>
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label={`Delete chat ${chat.title}`}
            onClick={() => onDeleteChat(chat)}
          >
            <Trash2 size={15} />
          </button>
        </li>
      ))}
    </ul>
  )
}

function Docs({ docs, error, activeId, onRetry, onOpen, onDelete }: Props) {
  if (error) return <LoadError message={error} onRetry={onRetry} />
  if (!docs) return <p className="sidebar-note">Loading…</p>
  if (docs.length === 0) return <p className="sidebar-note">PDFs you upload will appear here.</p>
  return (
    <ul>
      {docs.map((doc) => (
        <li key={doc.id} data-active={doc.id === activeId || undefined}>
          <button
            type="button"
            className="doc-link"
            aria-current={doc.id === activeId ? 'true' : undefined}
            title={doc.name}
            onClick={() => onOpen(doc.id)}
          >
            <DocIcon doc={doc} />
            <span>{doc.name}</span>
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label={`Delete ${doc.name}`}
            onClick={() => onDelete(doc)}
          >
            <Trash2 size={15} />
          </button>
        </li>
      ))}
    </ul>
  )
}

export function Sidebar(props: Props) {
  if (!props.signedIn)
    return (
      <nav className="sidebar" aria-label="Chats and PDFs">
        <div className="sidebar-note">
          <p>Sign in to keep your PDFs and chats in one place.</p>
          <button type="button" className="button" onClick={props.onSignIn}>
            Sign in
          </button>
        </div>
      </nav>
    )
  return (
    <nav className="sidebar" aria-label="Chats and PDFs">
      <section aria-labelledby="past-chats">
        <h2 id="past-chats">Past chats</h2>
        <Chats {...props} />
      </section>
      <section aria-labelledby="your-pdfs">
        <h2 id="your-pdfs">Your PDFs</h2>
        <Docs {...props} />
      </section>
    </nav>
  )
}
