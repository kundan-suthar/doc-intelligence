import { LogOut, PanelLeft, Plus } from 'lucide-react'
import type { User } from '../lib/types'

interface Props {
  user: User | null
  checkingSession: boolean
  sidebarOpen: boolean
  onToggleSidebar: () => void
  onNew: () => void
  onSignIn: () => void
  onSignOut: () => void
}

export function TopBar(props: Props) {
  return (
    <header className="topbar">
      <a className="brand" href="#/">
        <img src="/icon.svg" alt="" width="26" height="26" />
        PDF Chat
      </a>
      <button
        type="button"
        className="icon-button"
        aria-label="Toggle document list"
        aria-expanded={props.sidebarOpen}
        onClick={props.onToggleSidebar}
      >
        <PanelLeft size={18} />
      </button>
      <button type="button" className="button" onClick={props.onNew}>
        <Plus size={16} /> New
      </button>
      <span className="spacer" />
      {props.user ? (
        <>
          <span className="email">{props.user.email}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="Sign out"
            title="Sign out"
            onClick={props.onSignOut}
          >
            <LogOut size={18} />
          </button>
        </>
      ) : (
        !props.checkingSession && (
          <button type="button" className="button primary" onClick={props.onSignIn}>
            Sign in
          </button>
        )
      )}
    </header>
  )
}
