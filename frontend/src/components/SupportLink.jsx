import { KOFI_URL, canShowSupport } from '../utils/support'
import './SupportLink.css'

export default function SupportLink({ placement, className = 'support-btn', children = '☕ Support Pumpr' }) {
  if (!canShowSupport()) return null
  return (
    <a
      href={KOFI_URL}
      target="_blank"
      rel="noopener noreferrer"
      className={className}
      onClick={() => { if (typeof umami !== 'undefined') umami.track('support-clicked', { placement }) }}
    >
      {children}
    </a>
  )
}

export function SupportCard({ placement }) {
  if (!canShowSupport()) return null
  return (
    <div className="support-card">
      <p>Pumpr is free, with no ads. If it saved you money on fuel, you can help cover the running costs.</p>
      <SupportLink placement={placement} />
    </div>
  )
}
