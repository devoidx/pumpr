import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import './SetupPasswordPage.css'
import { useSEO } from '../hooks/useSEO'

export default function SetupPasswordPage() {
  useSEO({ noindex: true, path: '/setup-password' })
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [done, setDone] = useState(false)

  if (!token) return (
    <div className="setup-page">
      <div className="setup-inner">
        <h1>Invalid Link</h1>
        <p>This setup link is invalid or has expired.</p>
      </div>
    </div>
  )

  async function handleSubmit(e) {
    e.preventDefault()
    if (password.length < 8) { setError('Password must be at least 8 characters'); return }
    if (password !== confirm) { setError('Passwords do not match'); return }
    setLoading(true)
    setError(null)
    try {
      const res = await fetch('/api/v1/auth/setup-password', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token, password }),
      })
      const data = await res.json()
      if (!res.ok) {
        // Validation errors (422) arrive as a list
        const detail = Array.isArray(data.detail) ? data.detail[0]?.msg?.replace('Value error, ', '') : data.detail
        throw new Error(detail || 'Setup failed')
      }

      // The API has set the login cookie. A full page load picks it up.
      setDone(true)
      setTimeout(() => window.location.assign('/'), 1500)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  if (done) return (
    <div className="setup-page">
      <div className="setup-inner">
        <h1>⛽ Welcome to Pumpr!</h1>
        <p>Your password has been set. Redirecting you to the app…</p>
      </div>
    </div>
  )

  return (
    <div className="setup-page">
      <div className="setup-inner">
        <h1>⛽ Welcome to Pumpr!</h1>
        <p className="setup-sub">Set a password to finish creating your free account.</p>
        <form onSubmit={handleSubmit} className="setup-form">
          <label>Password
            <input
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="8+ characters, one capital, one number"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </label>
          <label>Confirm password
            <input
              type="password"
              value={confirm}
              onChange={e => setConfirm(e.target.value)}
              placeholder="Repeat password"
              autoComplete="new-password"
              required
            />
          </label>
          {error && <p className="setup-error">{error}</p>}
          <button type="submit" className="setup-btn" disabled={loading}>
            {loading ? 'Setting up…' : 'Set password →'}
          </button>
        </form>
      </div>
    </div>
  )
}
