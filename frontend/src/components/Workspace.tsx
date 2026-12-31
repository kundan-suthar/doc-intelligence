import { useEffect, useState } from 'react'
import type { Conversation, Doc } from '../lib/types'
import { isPreparing } from '../useDocuments'
import { ChatPanel } from './ChatPanel'
import { PdfViewer, type PageTarget } from './PdfViewer'

interface Props {
  doc: Doc
  /** The chat to show, or null for a new one. */
  chatId: string | null
  chatTitle: string | undefined
  /** Whether the document's latest chat is still being looked up. */
  findingChat: boolean
  onNewChat: () => void
  onChatStarted: (chat: Conversation, stillOpen: boolean) => void
  onChatChanged: () => void
  onDelete: () => void
}

export function Workspace({ doc, findingChat, onDelete, ...chat }: Props) {
  const [target, setTarget] = useState<PageTarget>({ page: 1, jump: 0 })
  const [pane, setPane] = useState<'chat' | 'pdf'>('chat')

  // On a phone, choosing a chat should also bring it into view.
  useEffect(() => setPane('chat'), [chat.chatId])

  let panel
  if (doc.status === 'failed') {
    panel = (
      <div className="chat-state">
        <h2>This PDF couldn’t be read</h2>
        <p className="muted">
          If it’s a long PDF, the AI service may have been busy: upload the same file again to
          continue where it stopped. Otherwise it may be damaged, have no readable text, or have too
          many scanned pages.
        </p>
        <button type="button" className="button danger" onClick={onDelete}>
          Delete PDF
        </button>
      </div>
    )
  } else if (isPreparing(doc)) {
    panel = (
      <div className="chat-state" role="status">
        <div className="scan" aria-hidden>
          <i />
          <i />
          <i />
          <i />
        </div>
        <h2>{doc.status === 'processing' ? 'Reading your PDF' : 'Waiting to be read'}</h2>
        <p className="muted">
          The chat opens by itself when it’s ready. Long or scanned PDFs take longer.
        </p>
      </div>
    )
  } else if (findingChat) {
    panel = (
      <div className="chat-state" role="status">
        <p className="muted">Loading chat…</p>
      </div>
    )
  } else {
    panel = (
      <ChatPanel
        doc={doc}
        {...chat}
        onOpenCitation={({ page, text }) => {
          if (page === null) return
          setTarget((current) => ({ page, text, jump: current.jump + 1 }))
          setPane('pdf')
        }}
      />
    )
  }

  return (
    <div className="workspace" data-pane={pane}>
      <div className="pane-switch" role="group" aria-label="View">
        {(['chat', 'pdf'] as const).map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={pane === name}
            onClick={() => setPane(name)}
          >
            {name === 'chat' ? 'Chat' : 'PDF'}
          </button>
        ))}
      </div>
      <PdfViewer doc={doc} target={target} />
      <section className="chat" aria-label="Chat">
        {panel}
      </section>
    </div>
  )
}
