import { useEffect, useState } from 'react'
import './About.css'
import { VERSION, BUILD_HASH } from '../version'
import PumpIcon from '../components/icons/PumpIcon'
import BoltIcon from '../components/icons/BoltIcon'
import { useSEO } from '../hooks/useSEO'
import { EUDataSource, NotGovernment } from '../components/DataSource'
import { DVLA_SOURCE, UK_FUEL_SOURCE } from '../constants/sources'
import SupportLink from '../components/SupportLink'
import { canShowSupport } from '../utils/support'

export default function About() {
  const [stationCount, setStationCount] = useState(null)
  useEffect(() => {
    fetch('/api/v1/prices/feed-health')
      .then(r => r.json())
      .then(d => setStationCount(d.station_count || null))
      .catch(() => {})
  }, [])
  useSEO({ title: 'About', description: 'About Pumpr — a free, independent UK fuel price tracker built by a solo developer.', path: '/about' })
  useEffect(() => { if (typeof umami !== 'undefined') umami.track('about-viewed') }, [])
  return (
    <div className="about-page">
      <div className="about-inner">

        <div className="about-hero">
          <div className="about-logo"><PumpIcon size={48} color="#f5a623" /><BoltIcon size={36} color="#2ecc71" /></div>
          <h1 className="about-title">Pumpr</h1>
          <p className="about-tagline">Real-time UK fuel prices & EV charging</p>
          <span className="about-version">v{VERSION} ({BUILD_HASH})</span>
        </div>

        <div className="about-section">
          <h2 className="about-section-title">What is Pumpr?</h2>
          <p className="about-body">
            Pumpr helps UK drivers find the cheapest fuel and nearest EV charging points.
            Prices are updated every 30 minutes from the official GOV.UK Fuel Finder scheme,
            covering {stationCount ? stationCount.toLocaleString() : '7,900'} petrol stations across England, Scotland, Wales and Northern Ireland.
            EV charging data is powered by Open Charge Map.
          </p>
          <p className="about-body"><strong><NotGovernment /></strong></p>
        </div>

        <div className="about-section">
          <h2 className="about-section-title">Data Sources</h2>
          <div className="about-sources">
            <a href={UK_FUEL_SOURCE.url} target="_blank" rel="noopener noreferrer" className="about-source-card">
              <div className="about-source-icon">🏛️</div>
              <div>
                <div className="about-source-name">GOV.UK Fuel Finder</div>
                <div className="about-source-desc">
                  Official UK government fuel price data under the Motor Fuel Price (Open Data) Regulations 2025
                </div>
              </div>
            </a>
            <a href="https://openchargemap.org" target="_blank" rel="noopener noreferrer" className="about-source-card">
              <div className="about-source-icon">⚡</div>
              <div>
                <div className="about-source-name">Open Charge Map</div>
                <div className="about-source-desc">
                  Community-maintained global registry of EV charging locations, licensed under Creative Commons
                </div>
              </div>
            </a>
            <a href="https://project-osrm.org" target="_blank" rel="noopener noreferrer" className="about-source-card">
              <div className="about-source-icon">🗺️</div>
              <div>
                <div className="about-source-name">OSRM</div>
                <div className="about-source-desc">
                  Open Source Routing Machine — powers real driving distance calculations
                </div>
              </div>
            </a>
            <a href="https://postcodes.io" target="_blank" rel="noopener noreferrer" className="about-source-card">
              <div className="about-source-icon">📮</div>
              <div>
                <div className="about-source-name">Postcodes.io</div>
                <div className="about-source-desc">
                  Free UK postcode lookup and geocoding API
                </div>
              </div>
            </a>
            <a href={DVLA_SOURCE.url} target="_blank" rel="noopener noreferrer" className="about-source-card">
              <div className="about-source-icon">🚗</div>
              <div>
                <div className="about-source-name">DVLA Vehicle Enquiry Service</div>
                <div className="about-source-desc">
                  Official DVLA API used to look up vehicle details by registration plate
                </div>
              </div>
            </a>
          </div>
          <div style={{ marginTop: '16px' }}><EUDataSource /></div>
        </div>

        {canShowSupport() && <div className="about-section">
          <h2 className="about-section-title">Support Pumpr</h2>
          <p className="about-body">
            Pumpr is free to use and built by one developer in their spare time.
            If you find it useful, consider supporting my work on Ko-fi — it helps keep the servers running and new features coming.
          </p>
          <SupportLink placement="about" className="about-kofi-btn">☕ Support on Ko-fi</SupportLink>
        </div>}

        <div className="about-section">
          <h2 className="about-section-title">Follow</h2>
          <div className="about-social">
            <a href="https://x.com/pumpr_app" target="_blank" rel="noopener noreferrer" className="about-social-link">
              <span className="about-social-icon">𝕏</span>
              <span>@pumpr_app</span>
            </a>
            <a href="https://bsky.app/profile/pumpr-app.bsky.social" target="_blank" rel="noopener noreferrer" className="about-social-link">
              <span className="about-social-icon">🦋</span>
              <span>pumpr-app.bsky.social</span>
            </a>
            <a href="https://mastodon.social/@pumpr" target="_blank" rel="noopener noreferrer" className="about-social-link">
              <span className="about-social-icon">🐘</span>
              <span>@pumpr@mastodon.social</span>
            </a>
            <a href="https://www.threads.net/@pumpr_app" target="_blank" rel="noopener noreferrer" className="about-social-link">
              <span className="about-social-icon">🧵</span>
              <span>@pumpr_app</span>
            </a>
            <a href="https://github.com/devoidx/pumpr" target="_blank" rel="noopener noreferrer" className="about-social-link">
              <span className="about-social-icon">⌥</span>
              <span>devoidx/pumpr</span>
            </a>
          </div>
        </div>

        <div className="about-section">
          <h2 className="about-section-title">Contact</h2>
          <p className="about-body">Found incorrect data or have a suggestion?</p>
          <a href="mailto:hello@pumpr.co.uk" className="about-contact-link">hello@pumpr.co.uk</a>
        </div>

        <div className="about-section">
          <h2 className="about-section-title">Legal</h2>
          <p className="about-body about-legal">
            Fuel price data is provided as-is from the GOV.UK Fuel Finder scheme.
            Prices may be up to 30 minutes old. Always verify prices at the pump before filling up.
            Pumpr is not affiliated with or endorsed by the UK Government, VE3 Global Ltd, or Open Charge Map.
          </p>
          <div className="about-legal-links">
            <a href="/privacy" className="about-legal-link">Privacy Policy</a>
          </div>
        </div>

      </div>
    </div>
  )
}
