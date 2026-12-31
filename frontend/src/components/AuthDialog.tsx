import { useState, type FormEvent } from 'react'
import * as api from '../lib/api'
import type { User } from '../lib/types'
import { Modal } from './Modal'

interface Props {
  reason: string
  onSignedIn: (user: User) => void
  onClose: () => void
}

export function AuthDialog({ reason, onSignedIn, onClose }: Props) {
  const [mode, setMode] = useState<'register' | 'signin'>(
    reason.startsWith('Create') ? 'register' : 'signin',
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const registering = mode === 'register'
  const title = registering ? 'Create account' : 'Sign in'

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const email = String(form.get('email'))
    const password = String(form.get('password'))
    setBusy(true)
    setError(null)
    try {
      if (registering) await api.register(email, password)
      onSignedIn(await api.signIn(email, password))
    } catch (cause) {
      setError((cause as Error).message)
      setBusy(false)
    }
  }

  return (
    <Modal title={title} onClose={onClose}>
      {reason && <p className="muted">{reason}</p>}
      <form onSubmit={submit}>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          Password
          <input
            name="password"
            type="password"
            autoComplete={registering ? 'new-password' : 'current-password'}
            minLength={registering ? 8 : undefined}
            required
          />
          {registering && <small>At least 8 characters</small>}
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="button primary" disabled={busy}>
          {busy ? 'One moment…' : title}
        </button>
      </form>
      <p className="muted switch">
        {registering ? 'Already have an account?' : 'New here?'}{' '}
        <button
          type="button"
          className="link"
          onClick={() => {
            setMode(registering ? 'signin' : 'register')
            setError(null)
          }}
        >
          {registering ? 'Sign in' : 'Create account'}
        </button>
      </p>
    </Modal>
  )
}
