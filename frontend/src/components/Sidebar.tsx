import { CircleAlert, FileText, LoaderCircle, Trash2 } from 'lucide-react'
import type { Doc } from '../lib/types'
import { isPreparing } from '../useDocuments'

interface Props {
  signedIn: boolean
  docs: Doc[] | null
  error: string | null
  activeId: string | null
  onRetry: () => void
  onOpen: (id: string) => void
  onDelete: (doc: Doc) => void
  onSignIn: () => void
}

function DocIcon({ doc }: { doc: Doc }) {
  if (isPreparing(doc)) return <LoaderCircle size={16} className="spin" aria-label="Preparing" />
  if (doc.status === 'failed')
    return <CircleAlert size={16} className="failed" aria-label="Failed" />
  return <FileText size={16} aria-hidden />
}

export function Sidebar(props: Props) {
  let content
  if (!props.signedIn) {
    content = (
      <div className="sidebar-note">
        <p>Sign in to keep your PDFs in one place.</p>
        <button type="button" className="button" onClick={props.onSignIn}>
          Sign in
        </button>
      </div>
    )
  } else if (props.error) {
    content = (
      <div className="sidebar-note">
        <p>{props.error}</p>
        <button type="button" className="button" onClick={props.onRetry}>
          Try again
        </button>
      </div>
    )
  } else if (!props.docs) {
    content = <p className="sidebar-note">Loading…</p>
  } else if (props.docs.length === 0) {
    content = <p className="sidebar-note">PDFs you upload will appear here.</p>
  } else {
    content = (
      <ul>
        {props.docs.map((doc) => (
          <li key={doc.id} data-active={doc.id === props.activeId || undefined}>
            <button
              type="button"
              className="doc-link"
              aria-current={doc.id === props.activeId ? 'page' : undefined}
              title={doc.name}
              onClick={() => props.onOpen(doc.id)}
            >
              <DocIcon doc={doc} />
              <span>{doc.name}</span>
            </button>
            <button
              type="button"
              className="icon-button"
              aria-label={`Delete ${doc.name}`}
              onClick={() => props.onDelete(doc)}
            >
              <Trash2 size={15} />
            </button>
          </li>
        ))}
      </ul>
    )
  }
  return (
    <nav className="sidebar" aria-label="Your PDFs">
      <h2>Your PDFs</h2>
      {content}
    </nav>
  )
}
