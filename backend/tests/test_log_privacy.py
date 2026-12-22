import logging

import pytest

from app.core.config import settings
from app.core.log_privacy import RedactingFormatter, redact
from app.services import email


@pytest.mark.parametrize("line,secret", [
    ('172.18.0.4:1 - "GET /api/v1/prices/cheapest?fuel=E10&lat=51.5012&lng=-0.1246 HTTP/1.0" 200', "51.5012"),
    ('"GET /api/v1/vehicles/lookup/AB12CDE HTTP/1.0" 200', "AB12CDE"),
    ("Client error for url 'http://router.project-osrm.org/table/v1/driving/-0.1246,51.5012;-0.2,51.6?sources=0'", "51.5012"),
    ("Client error for url 'https://api.openchargemap.io/v3/poi/?latitude=51.5012&key=abc123'", "abc123"),
    ("slowapi: ratelimit 10 per 1 hour (203.0.113.7) exceeded at endpoint: /api/v1/auth/register", "203.0.113.7"),
    ("Newsletter send failed for first.last+x@mail.example.co.uk: timeout", "example"),
])
def test_personal_data_is_redacted(line, secret):
    assert secret not in redact(line)


def test_useful_parts_survive():
    assert redact('"GET /api/v1/prices/cheapest?lat=1 HTTP/1.0" 200') == '"GET /api/v1/prices/cheapest?[removed] HTTP/1.0" 200'
    assert redact("Scheduler: price poll failed: timeout") == "Scheduler: price poll failed: timeout"


def test_tracebacks_are_redacted():
    try:
        raise ValueError("Key (email)=(driver@example.com) already exists")
    except ValueError:
        import sys
        record = logging.LogRecord("x", logging.ERROR, "", 0, "failed", None, sys.exc_info())
    out = RedactingFormatter(logging.Formatter()).format(record)
    assert "Traceback" in out and "driver@example.com" not in out


@pytest.mark.parametrize("environment,logged", [("dev", True), ("production", False)])
def test_unsent_email_text_is_only_logged_in_dev(monkeypatch, caplog, environment, logged):
    monkeypatch.setattr(settings, "environment", environment)
    monkeypatch.setattr(settings, "resend_api_key", "")
    monkeypatch.setattr(settings, "smtp_host", "")
    with caplog.at_level(logging.INFO):
        email._send("driver@example.com", "Reset", "<p></p>", "https://pumpr.co.uk/reset-password?token=SECRET")
    assert ("SECRET" in caplog.text) is logged
