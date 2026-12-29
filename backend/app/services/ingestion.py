import logging
import re
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.models import PriceRecord, Station
from app.services.fuel_finder_client import fuel_finder_client
from app.services.geocoding import lookup_postcodes_batch

logger = logging.getLogger(__name__)

UK_LAT_MIN, UK_LAT_MAX = 49.5, 61.0
UK_LNG_MIN, UK_LNG_MAX = -8.5, 2.0

def _valid_uk_coords(lat, lng) -> bool:
    """Check if coordinates are within UK bounding box."""
    if lat is None or lng is None:
        return False
    return UK_LAT_MIN <= lat <= UK_LAT_MAX and UK_LNG_MIN <= lng <= UK_LNG_MAX


def _fix_coords(lat, lng, postcode: str | None) -> tuple[float | None, float | None]:
    """Attempt to fix common coordinate errors before validation."""
    if lat is None or lng is None:
        return lat, lng
    # NI postcodes (BT*): longitude is often stored with wrong sign
    if postcode and postcode.upper().startswith('BT'):
        if lng > 0 and _valid_uk_coords(lat, -lng):
            return lat, -lng
        if lat < 0 and _valid_uk_coords(lng, -lat):
            return lng, -lat  # also swapped
    # Birmingham postcodes (B followed by digits, not BT/BN/BR/BL/BA/BS/BD/BB):
    # longitude is sometimes stored with wrong sign, placing station off the East coast
    if postcode and re.match(r'^B\d', postcode.upper().strip()):
        if lng > 0 and _valid_uk_coords(lat, -lng):
            return lat, -lng
    # Swapped lat/lng (e.g. birmingham road: lat=2.2, lng=52.3)
    if not _valid_uk_coords(lat, lng) and _valid_uk_coords(lng, lat):
        return lng, lat
    return lat, lng

FUEL_TYPE_MAP = {
    "E10":         "E10",
    "E5":          "E5",
    "B7_STANDARD": "B7",
    "B7_Standard": "B7",
    "B7_PREMIUM":  "SDV",
    "B7_Premium":  "SDV",
    "B10":         "B10",
    "HVO":         "HVO",
}

COUNTRY_MAP = {
    'ENGLAND': 'England', 'E': 'England',
    'SCOTLAND': 'Scotland', 'S': 'Scotland',
    'WALES': 'Wales', 'W': 'Wales',
    'NORTHERN IRELAND': 'Northern Ireland', 'N. IRELAND': 'Northern Ireland',
    'N': 'Northern Ireland', 'UNITED KINGDOM': 'England', 'UK': 'England',
}

SUPERMARKET_BRANDS = {
    'tesco', 'morrisons', 'sainsbury', 'asda', 'aldi', 'lidl',
    'waitrose', 'marks & spencer', 'm&s', 'co-op', 'cooperative'
}


def _normalise_country(raw: dict) -> str | None:
    country = (raw.get("location", {}).get("country") or "").strip().upper()
    return COUNTRY_MAP.get(country, raw.get("location", {}).get("country"))


def _is_supermarket(raw: dict) -> bool:
    brand = (raw.get('brand_name') or '').lower()
    return any(s in brand for s in SUPERMARKET_BRANDS)



BRAND_NORMALISE = {
    "esso": "ESSO",
    "bp": "BP",
    "shell": "SHELL",
    "tesco": "TESCO",
    "morrisons": "MORRISONS",
    "asda": "ASDA",
    "asda express": "ASDA",
    "sainsbury's": "SAINSBURY'S",
    "sainsburys": "SAINSBURY'S",
    "texaco": "TEXACO",
    "jet": "JET",
    "eg on the move": "EG ON THE MOVE",
    "gulf": "GULF",
    "valero": "VALERO",
    "murco": "MURCO",
    "maxol": "MAXOL",
    "applegreen": "APPLEGREEN",
    "certas": "CERTAS",
    "harvest energy": "HARVEST ENERGY",
    "q8": "Q8",
    "q8 petroleum": "Q8",
    "british petroleum co plc": "BP",
    "bp oil uk ltd": "BP",
    "harvest": "HARVEST ENERGY",
    "breeze harvest energy": "HARVEST ENERGY",
    "harvester energy": "HARVEST ENERGY",
}

BRAND_EXACT_MAP = {
    "cole and day - gulf": "GULF",
    "gulf-nisa whitworth road stn": "GULF",
    "gulf-nisa hollinwood service station": "GULF",
    "gulf sutton service station": "GULF",
    "gulf witham service station": "GULF",
    "highland group st neots": "HIGHLAND FUELS",
    "highland group st ives": "HIGHLAND FUELS",
    "highland group greenfields": "HIGHLAND FUELS",
    "highland fuels ltd": "HIGHLAND FUELS",
    "q8 petroleum ltd": "Q8",
}

BRAND_PREFIXES = [
    ("bp ", "BP"), ("bp-", "BP"), ("bpd", "BP"),
    ("shell ", "SHELL"), ("shell-", "SHELL"),
    ("gulf ", "GULF"), ("gulf-", "GULF"),
    ("jet ", "JET"), ("jet/", "JET"),
    ("texaco ", "TEXACO"),
    ("total ", "TOTAL ENERGIES"), ("totalenergies", "TOTAL ENERGIES"),
    ("murco ", "MURCO"),
    ("spar ", "SPAR"),
    ("valero ", "VALERO"),
    ("esso ", "ESSO"),
    ("sainsbury", "SAINSBURY'S"),
]

def _normalise_brand(brand: str | None) -> str | None:
    if not brand:
        return None
    b = brand.lower().strip()
    if b in BRAND_NORMALISE:
        return BRAND_NORMALISE[b]
    if b in BRAND_EXACT_MAP:
        return BRAND_EXACT_MAP[b]
    for prefix, canonical in BRAND_PREFIXES:
        if b.startswith(prefix):
            return canonical
    return brand.upper().strip()

async def sync_stations() -> int:
    """Fetch station metadata from API and upsert into DB. Returns count."""
    stations = await fuel_finder_client.get_stations()
    if not stations:
        logger.warning("No stations returned from API")
        return 0

    # Only geocode stations we haven't seen before (no county data yet)
    async with AsyncSessionLocal() as check_session:
        result = await check_session.execute(
            text("SELECT id FROM stations WHERE county IS NOT NULL")
        )
        known_ids = {row[0] for row in result.fetchall()}

    new_stations = [s for s in stations if s.get("node_id") not in known_ids]
    postcodes = [
        s.get("location", {}).get("postcode", "")
        for s in new_stations
        if s.get("location", {}).get("postcode")
    ]
    postcode_data: dict = {}
    if postcodes:
        for i in range(0, len(postcodes), 100):
            batch_result = await lookup_postcodes_batch(postcodes[i:i + 100])
            postcode_data.update(batch_result)
        logger.info(f"Geocoded {len(postcode_data)} new postcodes")

    async with AsyncSessionLocal() as session:
        for raw in stations:
            if raw.get("permanent_closure"):
                continue
            # Filter out test/dummy stations
            name = raw.get("trading_name", "").upper()
            if any(x in name for x in ["DUMMY", "PRE PROD", "WB 0749"]):
                continue

            location = raw.get("location", {})
            postcode = location.get("postcode") or ""
            clean_pc = postcode.replace(" ", "").upper()
            geo = postcode_data.get(clean_pc, {})

            county = geo.get("county") or None
            country = geo.get("country") or _normalise_country(raw)

            stmt = insert(Station).values(
                id=raw["node_id"],
                name=raw.get("trading_name", ""),
                brand=_normalise_brand(raw.get("brand_name")),
                operator=_normalise_brand(raw.get("brand_name")),
                address=", ".join(filter(None, [
                    location.get("address_line_1"),
                    location.get("address_line_2"),
                    location.get("city"),
                ])),
                postcode=postcode or None,
                latitude=_fix_coords(location.get("latitude"), location.get("longitude"), postcode)[0] if _valid_uk_coords(*_fix_coords(location.get("latitude"), location.get("longitude"), postcode)) else None,
                longitude=_fix_coords(location.get("latitude"), location.get("longitude"), postcode)[1] if _valid_uk_coords(*_fix_coords(location.get("latitude"), location.get("longitude"), postcode)) else None,
                country=country,
                county=county,
                phone=raw.get("public_phone_number"),
                amenities=raw.get("amenities", []),
                opening_times=raw.get("opening_times", {}),
                fuel_types=raw.get("fuel_types", []),
                is_motorway=bool(raw.get("is_motorway_service_station") or False),
                is_supermarket=_is_supermarket(raw),
                temporary_closure=bool(raw.get("temporary_closure") or False),
                permanent_closure=bool(raw.get("permanent_closure") or False),
            ).on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "name": raw.get("trading_name", ""),
                    "brand": _normalise_brand(raw.get("brand_name")),
                    "operator": _normalise_brand(raw.get("brand_name")),
                    "address": ", ".join(filter(None, [
                        location.get("address_line_1"),
                        location.get("address_line_2"),
                        location.get("city"),
                    ])),
                    "postcode": postcode or None,
                    **({
                        "latitude": _fix_coords(location.get("latitude"), location.get("longitude"), postcode)[0],
                        "longitude": _fix_coords(location.get("latitude"), location.get("longitude"), postcode)[1],
                    } if _valid_uk_coords(*_fix_coords(location.get("latitude"), location.get("longitude"), postcode)) else {}),
                    "phone": raw.get("public_phone_number"),
                    "amenities": raw.get("amenities", []),
                    "opening_times": raw.get("opening_times", {}),
                    "fuel_types": raw.get("fuel_types", []),
                    "is_motorway": bool(raw.get("is_motorway_service_station") or False),
                    "is_supermarket": _is_supermarket(raw),
                    "temporary_closure": bool(raw.get("temporary_closure") or False),
                    "permanent_closure": bool(raw.get("permanent_closure") or False),
                    "updated_at": datetime.utcnow(),
                },
            )
            await session.execute(stmt)
        await session.commit()

    # Mark stations absent from the feed as temporary closure
    api_ids = {s["node_id"] for s in stations if not s.get("permanent_closure")}
    async with AsyncSessionLocal() as absent_session:
        result = await absent_session.execute(
            text("SELECT id FROM stations WHERE permanent_closure = FALSE AND temporary_closure = FALSE")
        )
        db_ids = {row[0] for row in result.fetchall()}
        absent_ids = list(db_ids - api_ids)
        if absent_ids:
            await absent_session.execute(
                text("UPDATE stations SET temporary_closure = TRUE, updated_at = NOW() WHERE id = ANY(:ids)"),
                {"ids": absent_ids},
            )
            await absent_session.commit()
            logger.info(f"Marked {len(absent_ids)} stations as temporary closure (absent from feed)")

    logger.info(f"Synced {len(stations)} stations")
    return len(stations)


# Fallback hard limits per fuel type (pence)
FUEL_HARD_LIMITS = {
    "E10":  (100, 300),
    "E5":   (100, 320),
    "B7":   (100, 320),
    "SDV":  (100, 350),
    "B10":  (100, 350),
    "HVO":  (100, 400),
}

# Cache for median prices, refreshed each ingest run
_median_cache: dict[str, float] = {}


async def _get_median_prices(session) -> dict[str, float]:
    """Get median price per fuel type from recent price history."""
    result = await session.execute(text("""
        SELECT fuel_type, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price_pence) as median
        FROM price_history
        WHERE recorded_at > NOW() - INTERVAL '24 hours'
        GROUP BY fuel_type
    """))
    return {row.fuel_type: float(row.median) for row in result.fetchall()}


def _is_valid_price(fuel_type: str, price: float, medians: dict[str, float]) -> bool:
    """Validate price using dynamic median-based limits with hard floor/ceiling."""
    hard_min, hard_max = FUEL_HARD_LIMITS.get(fuel_type, (100, 400))
    if not (hard_min <= price <= hard_max):
        return False
    # If we have median data, also check within 40% of median
    if fuel_type in medians:
        median = medians[fuel_type]
        if price < median * 0.6 or price > median * 1.4:
            logger.warning(f"Price outlier: {fuel_type} {price}p (median {median}p)")
            return False
    return True


# A price is held as unconfirmed when it is JUMP_MIN_PENCE or more away from both
# the station's previous price and the UK median. Only for fuels where the
# cut-off was tested against price history.
JUMP_FUELS = {"E10", "E5", "B7"}
JUMP_MIN_PENCE = 10.0
# A price near any of the station's last few trusted prices is accepted, so a
# correction isn't held even if the bad price before it got through unflagged
RECENT_PRICES = 5


def _is_unconfirmed_jump(
    price: float, median: float | None, history: list[tuple[float, bool]]
) -> bool:
    """True if a price jumped away from the market and nothing backs it up yet.

    history is this station/fuel's stored (price, flagged) rows, newest first.
    The price stops being held once it changes again by a normal amount, returns
    to a recent trusted price, or the market moves to meet it.
    """
    if median is None or abs(price - median) < JUMP_MIN_PENCE:
        return False
    # Skip rows for the current price so that re-fetching it gives the same answer
    start = 0
    while start < len(history) and round(history[start][0], 2) == round(price, 2):
        start += 1
    earlier = history[start:]
    if not earlier:
        return False
    previous = earlier[0][0]
    # Moving towards the median is normal, e.g. a dear station cutting its price
    if median < price < previous or previous < price < median:
        return False
    refs = [previous]
    refs += [p for p, flagged in earlier if not flagged][:RECENT_PRICES]
    return all(abs(price - ref) >= JUMP_MIN_PENCE for ref in refs)


async def _find_unconfirmed_jumps(session, records: list[PriceRecord]) -> set[tuple[str, str]]:
    """Return the (station_id, fuel_type) keys whose new price should be held."""
    result = await session.execute(text("""
        SELECT fuel_type, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price_pence) AS median
        FROM latest_prices
        WHERE price_flagged = FALSE AND source_updated_at > NOW() - INTERVAL '14 days'
        GROUP BY fuel_type
    """))
    medians = {row.fuel_type: float(row.median) for row in result}
    candidates = {
        (r.station_id, r.fuel_type): r.price_pence
        for r in records
        if r.fuel_type in JUMP_FUELS
        and r.fuel_type in medians
        and abs(r.price_pence - medians[r.fuel_type]) >= JUMP_MIN_PENCE
    }
    if not candidates:
        return set()
    result = await session.execute(
        text("""
            SELECT station_id, fuel_type, price_pence, price_flagged
            FROM price_history
            WHERE station_id = ANY(:ids) AND fuel_type = ANY(:fuels)
              AND recorded_at > NOW() - INTERVAL '90 days'
            ORDER BY recorded_at DESC, id DESC
        """),
        {"ids": list({sid for sid, _ in candidates}), "fuels": sorted(JUMP_FUELS)},
    )
    history: dict[tuple[str, str], list[tuple[float, bool]]] = {}
    for row in result:
        history.setdefault((row.station_id, row.fuel_type), []).append(
            (float(row.price_pence), bool(row.price_flagged))
        )
    jumps = {
        key for key, price in candidates.items()
        if _is_unconfirmed_jump(price, medians[key[1]], history.get(key, []))
    }
    return jumps | _same_update(records, jumps)


def _same_update(records: list[PriceRecord], jumps: set[tuple[str, str]]) -> set[tuple[str, str]]:
    """Other petrol/diesel prices a station sent at the same moment as a held one.

    A bad update usually gets every fuel wrong, but petrol is often off by less
    than the cut-off.
    """
    updates = {
        (r.station_id, r.source_updated_at)
        for r in records
        if (r.station_id, r.fuel_type) in jumps and r.source_updated_at
    }
    return {
        (r.station_id, r.fuel_type)
        for r in records
        if r.fuel_type in JUMP_FUELS and (r.station_id, r.source_updated_at) in updates
    }


def _drop_repeats(records: list[PriceRecord]) -> list[PriceRecord]:
    """Keep one record per station and fuel, preferring the newest source timestamp.

    A fetch can return a station twice, and one repeat makes the whole
    latest_prices upsert fail.
    """
    best: dict[tuple[str, str], PriceRecord] = {}
    for r in records:
        key = (r.station_id, r.fuel_type)
        kept = best.get(key)
        if kept is None or (r.source_updated_at or datetime.min) >= (kept.source_updated_at or datetime.min):
            best[key] = r
    repeats = len(records) - len(best)
    if repeats:
        logger.warning(f"Dropped {repeats} repeated price records")
    return list(best.values())


# Track last successful price poll for incremental fetching
_last_price_poll_at: datetime | None = None
_last_successful_poll_at: datetime | None = None
_last_full_fetch_at: datetime | None = None

def get_last_successful_poll_at() -> datetime | None:
    return _last_successful_poll_at

async def ingest_prices() -> int:
    """Fetch current prices from API and write to price_history. Returns count."""
    global _last_price_poll_at, _last_successful_poll_at, _last_full_fetch_at

    # Use incremental fetch if we have a recent last poll (within 2 hours)
    # Fall back to full fetch on first run or after a long gap
    now_utc = datetime.utcnow()
    use_incremental = (
        _last_price_poll_at is not None
        and (now_utc - _last_price_poll_at).total_seconds() < 7200
    )

    # Safety net for anything the incremental fetch misses despite its overlap
    full_fetch_due = (
        _last_full_fetch_at is None
        or (now_utc - _last_full_fetch_at).total_seconds()
        >= settings.full_fetch_interval_hours * 3600
    )

    prices: list[dict] = []
    if full_fetch_due or not use_incremental:
        logger.info("Using full price fetch")
        try:
            prices = await fuel_finder_client.get_prices()
        except Exception as e:
            if not use_incremental:
                raise
            logger.warning(f"Full price fetch failed, using incremental instead: {type(e).__name__}: {e}")
        else:
            use_incremental = False

    if use_incremental:
        assert _last_price_poll_at is not None
        # Prices reach the feed a few minutes after their own timestamp, so one
        # stamped just before a poll can appear just after it. Starting from the
        # last poll skips those for good; look back further instead.
        since = _last_price_poll_at - timedelta(minutes=settings.incremental_overlap_minutes)
        logger.info(f"Using incremental price fetch since {since}")
        prices = await fuel_finder_client.get_prices_incremental(since)

    if not prices:
        if use_incremental:
            logger.info("No price changes since last poll")
            _last_price_poll_at = now_utc
            _last_successful_poll_at = now_utc
            return 0
        logger.warning("No prices returned from API")
        return 0

    # Get median prices for outlier detection
    async with AsyncSessionLocal() as session:
        medians = await _get_median_prices(session)

    now = datetime.utcnow()
    records: list[PriceRecord] = []

    for raw in prices:
        station_id = raw.get("node_id")
        if not station_id:
            continue
        for fuel_entry in raw.get("fuel_prices", []):
            api_fuel_type = fuel_entry.get("fuel_type")
            internal_fuel_type = FUEL_TYPE_MAP.get(api_fuel_type)
            if not internal_fuel_type:
                continue
            price = fuel_entry.get("price")
            if price is None:
                continue
            price = float(price)
            if not _is_valid_price(internal_fuel_type, price, medians):
                logger.warning(f"Rejected price {price}p for {internal_fuel_type} at {station_id}")
                continue
            flagged = False
            # Flag prices that are suspicious but within hard limits (low outliers)
            if internal_fuel_type in medians and price < medians[internal_fuel_type] * 0.6:
                logger.warning(f"Flagged suspicious price {price}p for {internal_fuel_type} at {station_id}")
                flagged = True
            # Flag prices that are high outliers (above 1.4x median) but passed hard limit
            if internal_fuel_type in medians and price > medians[internal_fuel_type] * 1.4:
                logger.warning(f"Flagged high price {price}p for {internal_fuel_type} at {station_id}")
                flagged = True
            # Flag prices not updated by supplier in 60+ days
            source_updated = _parse_dt(fuel_entry.get("price_last_updated"))
            if source_updated and (datetime.utcnow() - source_updated).days > 60:
                logger.warning(f"Flagged stale price {price}p for {internal_fuel_type} at {station_id} (last updated {source_updated.date()})")
                flagged = True
            records.append(
                PriceRecord(
                    station_id=station_id,
                    fuel_type=internal_fuel_type,
                    price_pence=price,
                    recorded_at=now,
                    source_updated_at=_parse_dt(fuel_entry.get("price_last_updated")),
                    price_flagged=flagged,
                )
            )

    records = _drop_repeats(records)

    async with AsyncSessionLocal() as session:
        # Filter out records for stations not in DB to avoid FK violations
        if records:
            station_ids = list({r.station_id for r in records})
            result = await session.execute(
                text("SELECT id FROM stations WHERE id = ANY(:ids)"),
                {"ids": station_ids}
            )
            known_ids = {row[0] for row in result.fetchall()}
            unknown = len(records) - sum(1 for r in records if r.station_id in known_ids)
            if unknown:
                logger.warning(f"Filtered {unknown} price records for unknown stations")
                records = [r for r in records if r.station_id in known_ids]
        held = await _find_unconfirmed_jumps(session, records) if records else set()
        for r in records:
            if (r.station_id, r.fuel_type) in held:
                logger.warning(f"Held unconfirmed price jump {r.price_pence}p for {r.fuel_type} at {r.station_id}")
                r.price_flagged = True
        # Only write history where the price changed. Full fetches (restart,
        # >2h gap) otherwise duplicate every station/fuel into price_history.
        history: list[PriceRecord] = records
        if records:
            cur = await session.execute(
                text(
                    "SELECT station_id, fuel_type, price_pence, price_flagged FROM latest_prices "
                    "WHERE station_id = ANY(:ids)"
                ),
                {"ids": list({r.station_id for r in records})},
            )
            current = {}
            was_flagged = {}
            for row in cur:
                key = (row.station_id, row.fuel_type)
                current[key] = round(float(row.price_pence), 2)
                was_flagged[key] = bool(row.price_flagged)
            history = [
                r for r in records
                if current.get((r.station_id, r.fuel_type)) != round(r.price_pence, 2)
            ]
            skipped = len(records) - len(history)
            if skipped:
                logger.info(f"price_history: skipped {skipped} unchanged prices")
            # Alerts, blog posts and station pages read price_history, so when an
            # unchanged price is newly held or released, update its stored row too.
            for r in records:
                key = (r.station_id, r.fuel_type)
                if current.get(key) != round(r.price_pence, 2) or was_flagged[key] == r.price_flagged:
                    continue
                if r.price_flagged and key not in held:
                    continue  # flagged for age only: history keeps its flag as before
                await session.execute(
                    text("""
                        UPDATE price_history SET price_flagged = :flagged
                        WHERE id = (
                            SELECT id FROM price_history
                            WHERE station_id = :sid AND fuel_type = :fuel
                            ORDER BY recorded_at DESC, id DESC LIMIT 1
                        ) AND ROUND(CAST(price_pence AS numeric), 2) = ROUND(CAST(:price AS numeric), 2)
                    """),
                    {"flagged": r.price_flagged, "sid": r.station_id, "fuel": r.fuel_type, "price": r.price_pence},
                )
        session.add_all(history)

        # Upsert into latest_prices for fast stats/query access. Same transaction
        # as the history rows, so station pages and rankings can't disagree.
        if records:
            await session.execute(text("""
                INSERT INTO latest_prices (station_id, fuel_type, price_pence, recorded_at, source_updated_at, price_flagged)
                SELECT unnest(CAST(:station_ids AS varchar[])), unnest(CAST(:fuel_types AS varchar[])), unnest(CAST(:prices AS float8[])),
                       unnest(CAST(:recorded_ats AS timestamp[])), unnest(CAST(:source_updated_ats AS timestamp[])), unnest(CAST(:flagged AS bool[]))
                ON CONFLICT (station_id, fuel_type) DO UPDATE SET
                    price_pence = EXCLUDED.price_pence,
                    recorded_at = EXCLUDED.recorded_at,
                    source_updated_at = EXCLUDED.source_updated_at,
                    price_flagged = EXCLUDED.price_flagged
                WHERE EXCLUDED.recorded_at >= latest_prices.recorded_at
            """), {
                "station_ids": [r.station_id for r in records],
                "fuel_types": [r.fuel_type for r in records],
                "prices": [r.price_pence for r in records],
                "recorded_ats": [r.recorded_at for r in records],
                "source_updated_ats": [r.source_updated_at for r in records],
                "flagged": [r.price_flagged for r in records],
            })
        await session.commit()

    flagged_count = sum(1 for r in records if r.price_flagged)
    logger.info(f"Ingested {len(records)} price records ({flagged_count} flagged)")
    _last_price_poll_at = now_utc
    _last_successful_poll_at = now_utc
    if not use_incremental:
        _last_full_fetch_at = now_utc
    return len(records)

def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        return None


SUPERSEDED_MAX = 150

SUPERSEDED_PAIRS_CTE = """
WITH f AS (
    SELECT s.id, replace(upper(coalesce(s.postcode, '')), ' ', '') AS pc,
           s.latitude AS lat, s.longitude AS lng, coalesce(s.is_motorway, false) AS mway,
           max(lp.source_updated_at) AS last_upd
    FROM stations s JOIN latest_prices lp ON lp.station_id = s.id
    WHERE (s.permanent_closure = FALSE OR s.permanent_closure IS NULL)
      AND s.latitude IS NOT NULL AND s.longitude IS NOT NULL
    GROUP BY s.id
),
pairs AS (
    SELECT DISTINCT ON (a.id) a.id AS stale_id, b.id AS successor_id
    FROM f a JOIN f b ON b.id <> a.id
      AND abs(a.lat - b.lat) < 0.001 AND abs(a.lng - b.lng) < 0.0015
      AND ((b.pc = a.pc AND a.pc <> '')
           OR (abs(a.lat - b.lat) < 0.0004 AND abs(a.lng - b.lng) < 0.0006))
    WHERE NOT a.mway
      AND a.last_upd < now() - interval '30 days'
      AND b.last_upd > a.last_upd + interval '14 days'
    ORDER BY a.id, b.last_upd DESC
)
"""


async def mark_superseded_stations() -> int:
    """Flag stale registrations replaced by a fresher one at the same forecourt.

    Operator changes create a new Fuel Finder station ID and the old one is
    rarely closed. Recomputed in full each run; the flag clears if an old
    registration resumes reporting.
    """
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(SUPERSEDED_PAIRS_CTE + "SELECT stale_id, successor_id FROM pairs")
        )
        pairs = {row.stale_id: row.successor_id for row in result}
        if len(pairs) > SUPERSEDED_MAX:
            logger.error(
                f"Superseded stations: {len(pairs)} candidates exceeds limit "
                f"{SUPERSEDED_MAX} - not applying"
            )
            return 0
        stale_ids = list(pairs)
        cleared = await session.execute(
            text(
                "UPDATE stations SET superseded_by = NULL, superseded_at = NULL "
                "WHERE superseded_by IS NOT NULL AND NOT (id = ANY(CAST(:ids AS varchar[])))"
            ),
            {"ids": stale_ids},
        )
        updated = await session.execute(
            text(
                "UPDATE stations s SET superseded_by = p.succ, superseded_at = now() "
                "FROM (SELECT unnest(CAST(:stale AS varchar[])) AS stale, "
                "unnest(CAST(:succ AS varchar[])) AS succ) p "
                "WHERE s.id = p.stale AND s.superseded_by IS DISTINCT FROM p.succ"
            ),
            {"stale": stale_ids, "succ": [pairs[i] for i in stale_ids]},
        )
        await session.commit()
    logger.info(
        f"Superseded stations: {len(pairs)} flagged "
        f"({getattr(updated, 'rowcount', 0)} new/changed, "
        f"{getattr(cleared, 'rowcount', 0)} cleared)"
    )
    return len(pairs)
