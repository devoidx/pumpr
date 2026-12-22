import { useState } from 'react'
import DeleteAccountForm from '../components/DeleteAccountForm'
import { useAuth } from '../hooks/useAuth'
import { useSEO } from '../hooks/useSEO'
import { openLogin } from '../utils/authModal'
import './Privacy.css'

// Google Play requires a public web page where people can ask for their account to be deleted.
// This URL goes in Play Console > App content > Data safety.
export default function DeleteAccountPage() {
  useSEO({ title: 'Delete your account', description: 'How to delete your Pumpr account and the data stored with it.', path: '/delete-account' })
  const { user, loading } = useAuth()
  const [deleted, setDeleted] = useState(false)

  return (
    <div className="privacy-page">
      <div className="privacy-inner">
        <h1 className="privacy-title">Delete your Pumpr account</h1>
        {deleted ? (
          <div className="privacy-section"><p>Your account and everything stored with it have been deleted.</p></div>
        ) : (
          <>
            <div className="privacy-section">
              <h2>Delete it yourself</h2>
              {loading ? null : user ? (
                <>
                  <p>You're signed in as {user.email}.</p>
                  <DeleteAccountForm onDeleted={() => setDeleted(true)} />
                </>
              ) : (
                <>
                  <p>Sign in and you can delete your account on this page. It's also under My Profile, on the website and in the Android app.</p>
                  <button className="auth-btn-primary" style={{ width: 'auto', marginTop: 0 }} onClick={openLogin}>Sign in</button>
                </>
              )}
            </div>
            <div className="privacy-section">
              <h2>Or ask us</h2>
              <p>
                If you can't sign in, email <a href="mailto:hello@pumpr.co.uk?subject=Delete%20my%20account" style={{ color: 'var(--amber)' }}>hello@pumpr.co.uk</a> from
                the address on the account. We'll delete it within 30 days.
              </p>
            </div>
            <div className="privacy-section">
              <h2>What is deleted</h2>
              <p>
                Your email address, display name, preferences, price alerts, vehicles, fuel fill-ups, saved places and favourite
                chargers. Web server logs, which include IP addresses, are kept for up to 7 days.
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
