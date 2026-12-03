"""Small, testable Origin policy for browser mutations."""
from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _origin_tuple(value: str) -> tuple[str, str, int] | None:
    """Parse a serialized HTTP origin and normalize its default port."""
    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme.lower()
        if (
            scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return None
        port = parsed.port
    except (TypeError, ValueError):
        return None

    if port is None:
        port = 443 if scheme == "https" else 80
    return scheme, parsed.hostname.lower(), port


def _request_origin(host: str | None, scheme: str | None) -> tuple[str, str, int] | None:
    """Construct the externally visible origin from forwarded request data."""
    external_scheme = (scheme or "").split(",", 1)[0].strip().lower()
    if external_scheme not in {"http", "https"} or not host:
        return None
    try:
        parsed_host = urlsplit(f"//{host.strip()}")
        if not parsed_host.hostname or parsed_host.username is not None or parsed_host.password is not None:
            return None
        port = parsed_host.port
    except (TypeError, ValueError):
        return None
    if port is None:
        port = 443 if external_scheme == "https" else 80
    return external_scheme, parsed_host.hostname.lower(), port


def origin_rejection(
    *,
    method: str,
    origin: str | None,
    host: str | None,
    scheme: str | None,
    has_session_cookie: bool,
    allowed_origins: Iterable[str],
) -> str | None:
    """Return a rejection message for unsafe requests, or ``None`` if allowed.

    Cookie-authenticated browser writes require a concrete Origin that matches
    the full external scheme/host/port or an explicitly allow-listed origin.
    Public forms and signature-validated server-to-server webhooks may omit
    Origin when they do not carry the PEGTech session cookie.
    """
    if method.upper() in SAFE_METHODS:
        return None
    if has_session_cookie and (not origin or origin == "null"):
        return "A valid Origin header is required for session requests."
    if not origin or origin == "null":
        return None

    request_origin = _origin_tuple(origin)
    if request_origin is None:
        return "Cross-site request rejected."

    same_origin = request_origin == _request_origin(host, scheme)
    configured_origins = {
        parsed
        for candidate in allowed_origins
        if (parsed := _origin_tuple(candidate)) is not None
    }
    if not same_origin and request_origin not in configured_origins:
        return "Cross-site request rejected."
    return None
