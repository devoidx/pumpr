import { EU_FUEL_SOURCES, UK_FUEL_SOURCE } from '../constants/sources'
import './DataSource.css'

export function SourceLink({ source }) {
  return <a className="source-link" href={source.url} target="_blank" rel="noopener noreferrer">{source.name}</a>
}

export function NotGovernment() {
  return <>Pumpr is independent and does not represent any government entity.</>
}

/** UK fuel price source and disclaimer. `compact` is the one-line version above the results list. */
export default function FuelDataSource({ compact = false, className = '' }) {
  return (
    <p className={`data-source ${compact ? 'data-source-compact' : ''} ${className}`}>
      {compact
        ? <>Prices: <SourceLink source={UK_FUEL_SOURCE} /> · Not a government app</>
        : <>Fuel prices from <SourceLink source={UK_FUEL_SOURCE} />. <NotGovernment /></>}
    </p>
  )
}

/** European price sources: one country, or all of them when `country` is left out. */
export function EUDataSource({ country }) {
  const one = EU_FUEL_SOURCES[country?.toLowerCase()]
  const sources = one ? [one] : Object.values(EU_FUEL_SOURCES)
  return (
    <p className="data-source">
      Official price sources:{' '}
      {sources.map((s, i) => (
        <span key={s.country}>
          {i > 0 && '; '}
          {!one && `${s.country}: `}
          <SourceLink source={s} />
          {s.via && <>, via <SourceLink source={s.via} /></>}
        </span>
      ))}
      . <NotGovernment />
    </p>
  )
}
