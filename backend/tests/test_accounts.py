"""Free accounts: what needs one, what doesn't, and how sign-up behaves. No database needed."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api.endpoints import auth
from app.auth.dependencies import get_current_user
from app.core.limiter import limiter
from app.db.session import get_db
from app.main import app
from app.models.user import User

pytestmark = pytest.mark.asyncio


def make_user(**kw) -> User:
    defaults = dict(
        id=uuid.uuid4(), email="driver@example.com", role="free", is_verified=True, is_active=True,
        password_hash="x", subscription_status="inactive", use_driving_distance=False,
    )
    return User(**{**defaults, **kw})


@pytest.fixture
def db():
    session = AsyncMock()
    session.add = MagicMock()
    result = MagicMock()
    result.all.return_value = []
    result.fetchall.return_value = []
    result.scalars.return_value.all.return_value = []
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result
    app.dependency_overrides[get_db] = lambda: session
    limiter.enabled = False
    yield session
    limiter.enabled = True
    app.dependency_overrides.clear()


@pytest.fixture
def emails(monkeypatch):
    sent = {"setup": AsyncMock(), "exists": AsyncMock()}
    monkeypatch.setattr(auth, "send_welcome_setup_email", sent["setup"])
    monkeypatch.setattr(auth, "send_account_exists_email", sent["exists"])
    return sent


ACCOUNT_ROUTES = ["/alerts/", "/fillups/", "/vehicles", "/vehicles/active", "/locations", "/locations/chargers/favourites"]


@pytest.mark.parametrize("path", ACCOUNT_ROUTES)
async def test_account_features_need_sign_in(client, db, path):
    assert (await client.get(f"/api/v1{path}")).status_code == 401


@pytest.mark.parametrize("path", ACCOUNT_ROUTES)
async def test_free_account_is_enough(client, db, path):
    app.dependency_overrides[get_current_user] = lambda: make_user(role="free")
    assert (await client.get(f"/api/v1{path}")).status_code == 200


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/alerts/", {"station_id": "s", "fuel_type": "E10", "alert_type": "below_pence", "threshold": 130}),
    ("POST", "/vehicles", {"registration": "AB12CDE"}),
    ("GET", "/vehicles/lookup/AB12CDE", None),
])
async def test_unverified_email_cannot_send_alerts_or_use_dvla(client, db, method, path, body):
    app.dependency_overrides[get_current_user] = lambda: make_user(is_verified=False)
    r = await client.request(method, f"/api/v1{path}", json=body)
    assert r.status_code == 403


async def test_alerts_are_capped(client, db):
    app.dependency_overrides[get_current_user] = lambda: make_user()
    db.scalar.return_value = 20
    r = await client.post("/api/v1/alerts/", json={
        "station_id": "s", "fuel_type": "E10", "alert_type": "below_pence", "threshold": 130,
    })
    assert r.status_code == 400
    assert "Maximum 20" in r.json()["detail"]


@pytest.mark.parametrize("path", ["create-checkout-session", "create-checkout-session-public"])
async def test_checkout_is_switched_off(client, db, path):
    app.dependency_overrides[get_current_user] = lambda: make_user()
    r = await client.post(f"/api/v1/stripe/{path}", json={"price_id": "anything"})
    assert r.status_code == 410


async def test_register_reply_does_not_reveal_existing_accounts(client, db, emails, monkeypatch):
    monkeypatch.setattr(auth, "_find_user_by_email", AsyncMock(return_value=None))
    new = await client.post("/api/v1/auth/register", json={"email": "New@Example.com"})
    monkeypatch.setattr(auth, "_find_user_by_email", AsyncMock(return_value=make_user()))
    existing = await client.post("/api/v1/auth/register", json={"email": "driver@example.com"})

    assert new.status_code == existing.status_code == 202
    assert new.json() == existing.json()
    assert emails["setup"].await_args.args[0] == "new@example.com"
    emails["exists"].assert_awaited_once_with("driver@example.com")


async def test_register_does_not_email_twice_within_cooldown(client, db, emails, monkeypatch):
    monkeypatch.setattr(auth, "_find_user_by_email", AsyncMock(return_value=make_user(is_verified=False)))
    db.scalar.return_value = datetime.now(timezone.utc) - timedelta(minutes=1)
    r = await client.post("/api/v1/auth/register", json={"email": "driver@example.com"})
    assert r.status_code == 202
    emails["setup"].assert_not_awaited()


@pytest.mark.parametrize("password", ["Sh0rt", "alllowercase1", "NoDigitsHere"])
async def test_setup_password_rejects_weak_passwords(client, db, password):
    r = await client.post("/api/v1/auth/setup-password", json={"token": "t", "password": password})
    assert r.status_code == 422
