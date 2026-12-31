import { useState, type ReactNode } from 'react'
import { Modal } from './Modal'

interface Props {
  /** What is deleted, e.g. "PDF". */
  kind: string
  children: ReactNode
  onConfirm: () => Promise<void>
  onClose: () => void
}

export function DeleteDialog({ kind, children, onConfirm, onClose }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function confirm() {
    setBusy(true)
    setError(null)
    try {
      await onConfirm()
      onClose()
    } catch (cause) {
      setError((cause as Error).message)
      setBusy(false)
    }
  }

  return (
    <Modal title={`Delete this ${kind}?`} onClose={onClose}>
      <p className="muted">{children}</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="actions">
        <button type="button" className="button" onClick={onClose}>
          Keep it
        </button>
        <button type="button" className="button danger" disabled={busy} onClick={confirm}>
          {busy ? 'Deleting…' : `Delete ${kind}`}
        </button>
      </div>
    </Modal>
  )
}
