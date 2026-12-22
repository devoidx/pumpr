import { useState } from 'react'
import { useAuth } from '../../hooks/useAuth'
import './AuthModal.css'

export default function RegisterModal({ onClose, onSwitchToLogin }) {
  const { register } = useAuth()
  const [email, setEmail]     = useState('')
  const [error, setError]     = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault(); setError(''); setLoading(true)
    try {
      const r = await register(email)
      setSuccess(r.message)
      if (typeof umami !== 'undefined') umami.track('signup-requested')
    }
    catch (err) { setError(err.message) }
    finally { setLoading(false) }
  }

  return (
    <div className="auth-overlay" onClick={onClose}>
      <div className="auth-modal" onClick={e => e.stopPropagation()}>
        <button className="auth-close" onClick={onClose} aria-label="Close">✕</button>
        <div className="auth-header"><span className="auth-logo">⛽</span><h2>Create a free account</h2></div>
        {success ? (
          <div className="auth-success-block">
            <p className="auth-success">{success}</p>
            <p className="auth-switch">The link works for 24 hours. Check your spam folder if it doesn't arrive.</p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="auth-form">
            <p style={{ color: 'var(--text2)', fontSize: '0.88rem', lineHeight: 1.5, margin: 0 }}>
              For price alerts, fuel spend tracking and your vehicle garage. Fuel prices and maps never need an account.
            </p>
            {error && <p className="auth-error">{error}</p>}
            <label htmlFor="register-email">Email</label>
            <input id="register-email" type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" required autoComplete="email" />
            <small className="auth-hint">We'll email you a link to set your password.</small>
            <button type="submit" className="auth-btn-primary" disabled={loading}>{loading ? 'Sending…' : 'Email me the link'}</button>
          </form>
        )}
        {!success && <p className="auth-switch">Already have an account? <button className="auth-link" onClick={onSwitchToLogin}>Sign in</button></p>}
      </div>
    </div>
  )
}
