import { useState } from 'react'
import { useAuth } from '../hooks/useAuth'

export default function DeleteAccountForm({ onDeleted }) {
  const { deleteAccount } = useAuth()
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault(); setBusy(true); setError('')
    try { await deleteAccount(password); onDeleted() }
    catch (err) { setError(err.message); setBusy(false) }
  }

  const danger = { fontSize: '13px', padding: '8px 14px', borderRadius: '6px', border: '1px solid #e74c3c', background: 'transparent', color: '#e74c3c', cursor: 'pointer' }

  if (!open) return <button type="button" onClick={() => setOpen(true)} style={danger}>Delete my account</button>

  return (
    <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <p style={{ color: 'var(--text2)', fontSize: '13px', lineHeight: 1.5, margin: 0 }}>
        This permanently deletes your account, price alerts, vehicles, fill-ups and saved places. It can't be undone.
      </p>
      <label style={{ color: 'var(--text2)', fontSize: '12px' }}>
        Enter your password to confirm
        <input
          type="password" value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password"
          style={{ display: 'block', width: '100%', boxSizing: 'border-box', marginTop: '4px', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--border2)', background: 'var(--surface2)', color: 'var(--text)', fontSize: '13px' }}
        />
      </label>
      {error && <p style={{ color: '#e74c3c', fontSize: '12px', margin: 0 }}>{error}</p>}
      <div style={{ display: 'flex', gap: '8px' }}>
        <button type="submit" disabled={busy} style={{ ...danger, background: '#c0392b', color: '#fff' }}>{busy ? 'Deleting…' : 'Delete permanently'}</button>
        <button type="button" onClick={() => { setOpen(false); setPassword(''); setError('') }} style={{ ...danger, borderColor: 'var(--border2)', color: 'var(--text2)' }}>Keep my account</button>
      </div>
    </form>
  )
}
