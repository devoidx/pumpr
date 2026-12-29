"""Fetch timing, and holding big price jumps until something confirms them."""
from datetime import datetime, timedelta

import pytest

from app.models.models import PriceRecord
from app.services import ingestion
from app.services.ingestion import _drop_repeats, _is_unconfirmed_jump, _same_update


def rows(*prices, flagged=()):
    return [(p, p in flagged) for p in prices]


def test_colton_diesel_is_held():
    assert _is_unconfirmed_jump(154.9, 178.7, rows(177.9, 178.9))


def test_jump_stays_held_when_fetched_again():
    assert _is_unconfirmed_jump(154.9, 178.7, rows(154.9, 177.9, 178.9))
    assert _is_unconfirmed_jump(154.9, 178.7, rows(154.9, 177.9, flagged=(154.9,)))


def test_return_to_normal_is_accepted():
    assert not _is_unconfirmed_jump(177.9, 178.7, rows(154.9, 177.9, flagged=(154.9,)))


def test_return_to_a_usual_price_far_from_the_median_is_accepted():
    assert not _is_unconfirmed_jump(199.9, 178.7, rows(146.9, 199.9, flagged=(146.9,)))


def test_correction_after_an_unflagged_bad_price_is_accepted():
    # Supermarket E5 normally sits over 10p below the UK median
    assert not _is_unconfirmed_jump(152.9, 165.9, rows(138.9, 152.9, 153.9))


def test_small_follow_up_change_confirms_the_jump():
    assert not _is_unconfirmed_jump(153.9, 178.7, rows(154.9, 177.9, flagged=(154.9,)))


def test_normal_change_at_an_unusually_cheap_station_is_accepted():
    assert not _is_unconfirmed_jump(158.9, 178.7, rows(159.9))


def test_catching_up_with_the_market_is_accepted():
    assert not _is_unconfirmed_jump(178.9, 178.7, rows(195.9))


def test_move_towards_the_market_is_accepted_even_if_still_far_from_it():
    assert not _is_unconfirmed_jump(189.9, 165.9, rows(199.9))
    assert not _is_unconfirmed_jump(150.9, 178.7, rows(139.9))


def test_no_history_or_median_is_accepted():
    assert not _is_unconfirmed_jump(154.9, 178.7, [])
    assert not _is_unconfirmed_jump(154.9, None, rows(177.9))


def test_other_fuels_from_the_same_update_are_held():
    bad = datetime(2026, 12, 24, 5, 46, 55)
    records = [
        PriceRecord(station_id=station, fuel_type=fuel, price_pence=price, source_updated_at=at)
        for station, fuel, price, at in [
            ("dronfield", "B7", 140.9, bad),
            ("dronfield", "E10", 134.9, bad),
            ("dronfield", "E5", 156.9, datetime(2026, 12, 23, 6, 0)),
            ("elsewhere", "E10", 144.9, bad),
        ]
    ]
    assert _same_update(records, {("dronfield", "B7")}) == {("dronfield", "B7"), ("dronfield", "E10")}


def test_station_returned_twice_keeps_the_newest_price():
    old, new = datetime(2026, 12, 24, 5, 57), datetime(2026, 12, 24, 7, 48)

    def record(price, at, station="colton"):
        return PriceRecord(station_id=station, fuel_type="B7", price_pence=price, source_updated_at=at)

    for order in ([record(177.9, new), record(154.9, old)], [record(154.9, old), record(177.9, new)]):
        assert [r.price_pence for r in _drop_repeats(order)] == [177.9]
    assert len(_drop_repeats([record(177.9, new), record(176.9, None, "tamworth")])) == 2


@pytest.fixture
def fetches(mocker):
    """Record which kind of fetch ran. Empty results end ingest_prices before any DB use."""
    calls = []

    async def full():
        calls.append("full")
        return []

    async def incremental(since):
        calls.append("incremental")
        return []

    mocker.patch.object(ingestion.fuel_finder_client, "get_prices", full)
    mocker.patch.object(ingestion.fuel_finder_client, "get_prices_incremental", incremental)
    return calls


def set_clock(mocker, poll_minutes_ago, full_hours_ago):
    now = datetime.utcnow()
    mocker.patch.object(ingestion, "_last_price_poll_at", now - timedelta(minutes=poll_minutes_ago))
    mocker.patch.object(ingestion, "_last_full_fetch_at", now - timedelta(hours=full_hours_ago))
    mocker.patch.object(ingestion, "_last_successful_poll_at", None)


async def test_incremental_between_full_fetches(mocker, fetches):
    set_clock(mocker, poll_minutes_ago=30, full_hours_ago=1)
    await ingestion.ingest_prices()
    assert fetches == ["incremental"]


async def test_incremental_looks_back_past_the_last_poll(mocker, fetches):
    set_clock(mocker, poll_minutes_ago=30, full_hours_ago=1)
    last_poll = ingestion._last_price_poll_at
    seen = []

    async def incremental(since):
        seen.append(since)
        return []

    mocker.patch.object(ingestion.fuel_finder_client, "get_prices_incremental", incremental)
    await ingestion.ingest_prices()
    assert seen == [last_poll - timedelta(minutes=60)]


async def test_full_fetch_when_due(mocker, fetches):
    set_clock(mocker, poll_minutes_ago=30, full_hours_ago=3)
    await ingestion.ingest_prices()
    assert fetches == ["full"]


async def test_failed_full_fetch_falls_back_to_incremental(mocker, fetches):
    set_clock(mocker, poll_minutes_ago=30, full_hours_ago=3)

    async def broken():
        raise RuntimeError("feed down")

    mocker.patch.object(ingestion.fuel_finder_client, "get_prices", broken)
    await ingestion.ingest_prices()
    assert fetches == ["incremental"]
