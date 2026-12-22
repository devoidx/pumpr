import ipaddress
from collections.abc import Callable

from fastapi import HTTPException, Request, status
from limits import RateLimitItem, parse
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])

_NO_VISITOR = "shared"


def visitor_key(request: Request) -> str:
    """The visitor's own address. Behind nginx, get_remote_address is the same for everyone,
    and the address nginx sees is one of Cloudflare's, which changes between requests.

    Cloudflare sets this header and overwrites any value a visitor sends. Someone who reaches the server
    without going through Cloudflare could fake it, so routes that send email keep an overall limit too.
    """
    try:
        address = ipaddress.ip_address(request.headers.get("cf-connecting-ip", ""))
    except ValueError:
        return _NO_VISITOR
    if address.version == 6:  # one home or phone usually has a whole /64 to pick addresses from
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def per_visitor(limit: str) -> Callable[[str], str]:
    """Without a visitor address everyone shares one allowance, so make it large (zeolite, direct access)."""
    return lambda key: "100/minute" if key == _NO_VISITOR else limit


def everyone() -> str:
    """Overall limit for routes that send email. Use it above the per-visitor limit, which must be checked first:
    otherwise one visitor's blocked requests would use up everyone else's allowance. It is a function because
    slowapi checks fixed limits before computed ones, whatever the order."""
    return "20/minute;60/hour"


def _failed_logins(request: Request) -> tuple[RateLimitItem, str]:
    visitor = visitor_key(request)
    return parse("100/15 minutes" if visitor == _NO_VISITOR else "10/15 minutes"), visitor


def check_failed_logins(request: Request) -> None:
    """Slow down password guessing. Counted per visitor, never per account, so nobody can lock someone else out."""
    item, visitor = _failed_logins(request)
    if limiter.enabled and not limiter.limiter.test(item, "failed-login", visitor):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-ins. Wait 15 minutes, or reset your password.",
        )


def count_failed_login(request: Request) -> None:
    if limiter.enabled:
        item, visitor = _failed_logins(request)
        limiter.limiter.hit(item, "failed-login", visitor)


def may_email(kind: str, address: str, limit: str) -> bool:
    """Whether one more email of this kind can go to this address. Counts are in memory, so a restart clears them."""
    if not limiter.enabled:
        return True
    return limiter.limiter.hit(parse(limit), f"email-{kind}", address.lower())
