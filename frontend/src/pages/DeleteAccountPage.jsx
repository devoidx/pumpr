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
        <p className="privacy-updated">For the Pumpr website and Android app</p>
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
                  <ol>
                    <li>Sign in with the button below, or sign in and open My Profile on the website or in the app.</li>
                    <li>Choose <strong>Delete my account</strong>.</li>
                    <li>Enter your password and choose <strong>Delete permanently</strong>. It happens straight away.</li>
                  </ol>
                  <button className="auth-btn-primary" style={{ width: 'auto', marginTop: 0 }} onClick={openLogin}>Sign in</button>
                </>
              )}
            </div>
            <div className="privacy-section">
              <h2>Or ask us</h2>
              <p>
                If you can't sign in, or only want some of your data deleted, email <a href="mailto:hello@pumpr.co.uk?subject=Delete%20my%20account" style={{ color: 'var(--amber)' }}>hello@pumpr.co.uk</a> from
                the address on the account. We'll delete it within 30 days.
              </p>
            </div>
            <div className="privacy-section">
              <h2>What is deleted</h2>
              <p>
                Your email address, password, display name, preferences, price alerts, vehicles and registrations, fuel
                fill-ups, saved places and favourite chargers.
              </p>
            </div>
            <div className="privacy-section">
              <h2>What is kept, and for how long</h2>
              <ul>
                <li><strong>Web server logs</strong>, which include IP addresses and can include locations you searched and registrations you looked up: up to 7 days.</li>
                <li><strong>A private copy of our database</strong>, used for testing and replaced every night: your data normally goes within 24 hours.</li>
                <li><strong>Feedback you sent us</strong>, with the name and email you gave: until you ask us to delete it. Mention it in your email and we'll remove it too.</li>
                <li><strong>Driving distance lookups</strong>, which hold a starting point but nothing that links it to you: up to 48 hours.</li>
                <li><strong>Anonymous usage statistics</strong>: these aren't linked to your account, so we can't pick yours out.</li>
              </ul>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
