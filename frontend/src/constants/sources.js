// Public, official pages for the government data Pumpr shows. Google Play requires a working
// link to the original source and a statement that the app isn't a government one.
export const UK_FUEL_SOURCE = {
  name: 'GOV.UK Fuel Finder',
  url: 'https://www.gov.uk/guidance/access-the-latest-fuel-prices-and-forecourt-data-via-api-or-email',
}

export const DVLA_SOURCE = {
  name: 'DVLA on GOV.UK',
  url: 'https://www.gov.uk/get-vehicle-information-from-dvla',
}

export const EU_FUEL_SOURCES = {
  fr: {
    country: 'France',
    name: 'French government open data (data.gouv.fr)',
    url: 'https://www.data.gouv.fr/datasets/prix-des-carburants-en-france-flux-instantane-v2-amelioree',
  },
  it: {
    country: 'Italy',
    name: 'Italian Ministry of Enterprises (MIMIT)',
    url: 'https://www.mimit.gov.it/it/open-data/elenco-dataset/carburanti-prezzi-praticati-e-anagrafica-degli-impianti',
  },
  es: {
    country: 'Spain',
    name: 'Spanish Ministry for the Ecological Transition (MITECO)',
    url: 'https://www.miteco.gob.es/es/energia/servicios/consultas-de-carburantes.html',
  },
  // Germany's regulator collects the prices but publishes them only through services such as Tankerkönig.
  de: {
    country: 'Germany',
    name: 'German Federal Cartel Office (Bundeskartellamt)',
    url: 'https://bundeskartellamt.de/EN/Tasks/markettransparencyunit_fuels/markettransparencyunit_fuels.html',
    via: { name: 'Tankerkönig', url: 'https://creativecommons.tankerkoenig.de' },
  },
}
