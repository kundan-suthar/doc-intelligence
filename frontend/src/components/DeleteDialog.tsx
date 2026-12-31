import { useState } from 'react'
import type { Doc } from '../lib/types'
import { Modal } from './Modal'

interface Props {
  doc: Doc
  onConfirm: () => Promise<void>
  onClose: () => void
}

export function DeleteDialog({ doc, onConfirm, onClose }: Props) {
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
    <Modal title="Delete this PDF?" onClose={onClose}>
      <p className="muted">
        “{doc.name}” and its chat will be removed. This can’t be undone.
      </p>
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
          {busy ? 'Deleting…' : 'Delete PDF'}
        </button>
      </div>
    </Modal>
  )
}
