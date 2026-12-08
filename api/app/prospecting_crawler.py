"""Bounded, robots-aware fetcher for explicitly approved public sources.

This module uses only Python's standard library. It fetches no data until a
staff member explicitly submits page URLs for an owner-approved source and the
API-level crawl switch is enabled. Redirects and non-public IP destinations are
rejected; page contents are parsed in memory and discarded after minimal audit
metadata and published email candidates are saved.
"""
from __future__ import annotations

from dataclasses import dataclass
from email_validator import EmailNotValidError, validate_email
from hashlib import sha256
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from typing import Any, Optional
from urllib.parse import parse_qsl, quote, unquote, urlsplit
from urllib.robotparser import RobotFileParser

from app.config import (
    PROSPECTING_HTTP_TIMEOUT_SECONDS,
    PROSPECTING_MAX_HTML_BYTES,
    PROSPECTING_MAX_ROBOTS_DELAY_SECONDS,
    PROSPECTING_MIN_REQUEST_INTERVAL_SECONDS,
)


USER_AGENT = "PEGTechProspecting/1.0 (+https://pegtech.co)"
ROBOTS_MAX_BYTES = 256_000
MAX_EMAILS_PER_PAGE = 30
_SENSITIVE_QUERY_KEYS = {
    "token", "accesstoken", "refreshtoken", "idtoken", "apikey", "clientsecret",
    "password", "passwd", "secret", "session", "sessionid", "signature", "sig",
    "auth", "authorization", "code", "codeverifier", "state", "nonce", "jwt",
    "bearer", "credential", "cookie", "csrf", "key", "email", "phone", "mobile",
    "contact", "q", "query", "search",
}
_EMAIL_RE = re.compile(
    r"(?i)(?<![a-z0-9.!#$%&'*+/=?^_`{|}~-])"
    r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+"
)


class CrawlError(Exception):
    """An external fetch/policy failure that should be reported without secrets."""


class CrawlPolicyError(CrawlError):
    """A safe fetch cannot proceed under the source's current crawl policy."""


@dataclass(frozen=True)
class FetchResponse:
    status: int
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True)
class PageContact:
    email: str
    full_name: Optional[str] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    profile_url: Optional[str] = None


@dataclass(frozen=True)
class ParsedPage:
    title: Optional[str]
    contacts: list[PageContact]
    content_sha256: str


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to a vetted IP while retaining hostname SNI/certificate checks."""

    def __init__(self, hostname: str, resolved_ip: str, *, timeout: float):
        super().__init__(hostname, port=443, timeout=timeout, context=ssl.create_default_context())
        self._resolved_ip = resolved_ip

    def connect(self) -> None:
        if self._tunnel_host:
            raise CrawlPolicyError("Proxy tunnels are not supported for public-source fetches.")
        raw = socket.create_connection((self._resolved_ip, self.port), self.timeout, self.source_address)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def _public_ip_for(hostname: str) -> str:
    try:
        answers = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise CrawlError("The approved source hostname could not be resolved.") from exc
    addresses: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
    for answer in answers:
        raw_ip = answer[4][0]
        try:
            parsed = ipaddress.ip_address(raw_ip)
        except ValueError as exc:
            raise CrawlPolicyError("The source hostname resolved to an invalid network address.") from exc
        if not parsed.is_global:
            raise CrawlPolicyError("The source hostname resolved to a private or reserved network address.")
        addresses.add(parsed)
    if not addresses:
        raise CrawlError("The approved source hostname has no usable public address.")
    # Prefer IPv4 where a site publishes both families: some API hosts do not
    # have outbound IPv6 routing. Pinning still prevents a second DNS lookup.
    selected = sorted(addresses, key=lambda address: (address.version != 4, address.compressed))[0]
    return selected.compressed


def _request_target(url: str) -> tuple[str, str]:
    try:
        parts = urlsplit(url)
        hostname = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        port = parts.port
    except (UnicodeError, ValueError) as exc:
        raise CrawlPolicyError("The page URL is malformed.") from exc
    if parts.scheme.lower() != "https" or not hostname or port not in (None, 443):
        raise CrawlPolicyError("Only HTTPS pages on the approved standard web port are supported.")
    if parts.username or parts.password or parts.fragment:
        raise CrawlPolicyError("Page URLs cannot include credentials or fragments.")
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")
    target = path + (f"?{query}" if query else "")
    if any(char in target for char in ("\r", "\n")):
        raise CrawlPolicyError("The page URL contains invalid characters.")
    return hostname, target


def fetch_https(url: str, *, max_bytes: int) -> FetchResponse:
    """Fetch a single HTTPS URL without redirects and with a strict byte cap."""
    hostname, target = _request_target(url)
    pinned_ip = _public_ip_for(hostname)
    connection = _PinnedHTTPSConnection(hostname, pinned_ip, timeout=PROSPECTING_HTTP_TIMEOUT_SECONDS)
    try:
        connection.request(
            "GET",
            target,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8,*/*;q=0.1",
                "Accept-Encoding": "identity",
                "Connection": "close",
            },
        )
        response = connection.getresponse()
        headers = {key.lower(): value for key, value in response.getheaders()}
        content_length = headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > max_bytes:
                    raise CrawlPolicyError("The response exceeds PEGTech's configured size limit.")
            except ValueError:
                pass
        encoding = headers.get("content-encoding", "identity").strip().lower()
        if encoding not in ("", "identity"):
            raise CrawlPolicyError("Compressed responses are not accepted by this bounded fetcher.")
        body = response.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise CrawlPolicyError("The response exceeds PEGTech's configured size limit.")
        return FetchResponse(status=response.status, headers=headers, body=body)
    except CrawlError:
        raise
    except (OSError, ssl.SSLError, http.client.HTTPException, TimeoutError) as exc:
        raise CrawlError("The public page could not be fetched safely.") from exc
    finally:
        connection.close()


def load_robots(origin_url: str) -> tuple[Optional[RobotFileParser], str, Optional[float]]:
    """Fetch and parse robots.txt; unknown/blocked policies fail closed."""
    robots_url = origin_url.rstrip("/") + "/robots.txt"
    response = fetch_https(robots_url, max_bytes=ROBOTS_MAX_BYTES)
    if response.status == 404:
        return None, "not_found", None
    if response.status != 200:
        raise CrawlPolicyError(f"robots.txt returned HTTP {response.status}; no page content was fetched.")
    content_type = response.headers.get("content-type", "").lower()
    if content_type and not ("text/plain" in content_type or "application/octet-stream" in content_type):
        raise CrawlPolicyError("robots.txt did not return a plain-text response; no page content was fetched.")
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(response.body.decode("utf-8-sig", errors="replace").splitlines())
    delay = parser.crawl_delay(USER_AGENT)
    if delay is None:
        delay = parser.crawl_delay("*")
    delay_value = float(delay) if delay is not None else 0.0
    if delay_value > PROSPECTING_MAX_ROBOTS_DELAY_SECONDS:
        raise CrawlPolicyError(
            "The source requests a crawl delay longer than PEGTech's worker limit; use manual review instead."
        )
    return parser, "available", delay_value


def robots_allows(parser: Optional[RobotFileParser], url: str) -> bool:
    return parser is None or parser.can_fetch(USER_AGENT, url)


def wait_between_requests(robots_delay: Optional[float]) -> None:
    delay = max(float(PROSPECTING_MIN_REQUEST_INTERVAL_SECONDS), float(robots_delay or 0))
    if delay > 0:
        time.sleep(delay)


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.description: Optional[str] = None
        self.mailto_values: list[str] = []
        self.jsonld_parts: list[str] = []
        self._active_jsonld: Optional[list[str]] = None
        self._ignore_depth = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        values = {key.lower(): (value or "") for key, value in attrs}
        if tag == "title":
            self._in_title = True
        if tag == "meta" and values.get("name", "").lower() in {"description", "og:description"}:
            self.description = self.description or values.get("content", "").strip() or None
        if tag == "meta" and values.get("property", "").lower() == "og:description":
            self.description = self.description or values.get("content", "").strip() or None
        if tag == "a" and values.get("href", "").lower().startswith("mailto:"):
            mailto = values["href"][7:].split("?", 1)[0].strip()
            if mailto:
                self.mailto_values.append(unquote(mailto))
        if tag == "script" and "ld+json" in values.get("type", "").lower():
            self._active_jsonld = []
        if self._ignore_depth:
            self._ignore_depth += 1
        elif tag in {"script", "style", "noscript", "svg", "template"}:
            self._ignore_depth = 1

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        if tag == "script" and self._active_jsonld is not None:
            self.jsonld_parts.append("".join(self._active_jsonld))
            self._active_jsonld = None
        if self._ignore_depth:
            self._ignore_depth = max(0, self._ignore_depth - 1)

    def handle_data(self, data: str) -> None:
        if self._active_jsonld is not None:
            self._active_jsonld.append(data)
            return
        if self._ignore_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        if data.strip():
            self.text_parts.append(data)


def _normal_email(value: str) -> Optional[str]:
    value = value.strip().strip(".,;:()[]<>\"'")
    if len(value) > 254:
        return None
    try:
        return validate_email(value, check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return None


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


def _walk_jsonld(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            if isinstance(child, (dict, list)):
                yield from _walk_jsonld(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_jsonld(child)


def _jsonld_people(raw_blocks: list[str]) -> tuple[dict[str, dict[str, Optional[str]]], Optional[str]]:
    people: dict[str, dict[str, Optional[str]]] = {}
    organization_name: Optional[str] = None
    for raw in raw_blocks[:20]:
        if len(raw) > 200_000:
            continue
        try:
            decoded = json.loads(raw)
        except (json.JSONDecodeError, RecursionError):
            continue
        for item in _walk_jsonld(decoded):
            types = {str(value).lower().rsplit("/", 1)[-1] for value in _as_list(item.get("@type", []))}
            if "organization" in types and not organization_name:
                raw_name = item.get("name")
                if isinstance(raw_name, str):
                    organization_name = raw_name.strip()[:255] or None
            if "person" not in types:
                continue
            email = item.get("email")
            if isinstance(email, str):
                normalized = _normal_email(email.removeprefix("mailto:"))
                if normalized:
                    works_for = item.get("worksFor")
                    if isinstance(works_for, list):
                        works_for = works_for[0] if works_for else None
                    company = works_for.get("name") if isinstance(works_for, dict) else None
                    if not isinstance(company, str):
                        company = None
                    name = item.get("name") if isinstance(item.get("name"), str) else None
                    title = item.get("jobTitle") if isinstance(item.get("jobTitle"), str) else None
                    profile = item.get("url") if isinstance(item.get("url"), str) else None
                    people[normalized] = {
                        "full_name": name.strip()[:200] or None if name else None,
                        "job_title": title.strip()[:255] or None if title else None,
                        "company_name": company.strip()[:255] or None if company else None,
                        "profile_url": profile.strip()[:1000] or None if profile else None,
                    }
    return people, organization_name


def parse_html_page(body: bytes, content_type: str) -> ParsedPage:
    """Extract only published email addresses and optional schema.org identity hints."""
    match = re.search(r"charset\s*=\s*['\"]?([^;\s'\"]+)", content_type, flags=re.I)
    charset = match.group(1) if match else "utf-8"
    try:
        decoded = body.decode(charset, errors="replace")
    except LookupError:
        decoded = body.decode("utf-8", errors="replace")
    parser = _PageParser()
    try:
        parser.feed(decoded)
        parser.close()
    except Exception:
        # HTMLParser is deliberately tolerant, but malformed source markup
        # must not abort the entire small batch.
        pass

    emails: set[str] = set()
    for candidate in parser.mailto_values:
        normalized = _normal_email(candidate)
        if normalized:
            emails.add(normalized)
    visible_text = " ".join(parser.text_parts)
    for candidate in _EMAIL_RE.findall(visible_text):
        normalized = _normal_email(candidate)
        if normalized:
            emails.add(normalized)
        if len(emails) >= MAX_EMAILS_PER_PAGE:
            break

    people, organization_name = _jsonld_people(parser.jsonld_parts)
    emails.update(people.keys())
    title = " ".join(" ".join(parser.title_parts).split())[:500] or None
    title = title or organization_name
    contacts: list[PageContact] = []
    for email in sorted(emails)[:MAX_EMAILS_PER_PAGE]:
        person = people.get(email, {})
        contacts.append(
            PageContact(
                email=email,
                full_name=person.get("full_name"),
                job_title=person.get("job_title"),
                company_name=person.get("company_name") or organization_name or title,
                profile_url=person.get("profile_url"),
            )
        )
    return ParsedPage(title=title, contacts=contacts, content_sha256=sha256(body).hexdigest())


def _is_sensitive_query_key(value: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", value.casefold())
    return normalized in _SENSITIVE_QUERY_KEYS


def validate_explicit_page_url(url: str, approved_hostname: str) -> str:
    """Canonicalize a staff-supplied URL and bind it to the exact approved host."""
    hostname, _target = _request_target(url)
    try:
        parts = urlsplit(url)
        input_host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        port = parts.port
    except (UnicodeError, ValueError) as exc:
        raise CrawlPolicyError("A submitted page URL is malformed.") from exc
    approved_hostname = approved_hostname.encode("idna").decode("ascii").lower().rstrip(".")
    if hostname != approved_hostname or port not in (None, 443):
        raise CrawlPolicyError("Every page URL must use the exact HTTPS hostname approved for this source.")
    if input_host != hostname:
        raise CrawlPolicyError("The submitted URL hostname did not normalize safely.")
    if any(_is_sensitive_query_key(key) for key, _value in parse_qsl(parts.query, keep_blank_values=True)):
        raise CrawlPolicyError("Page URLs cannot include secret, personal-data, or search query parameters.")
    return parts.geturl()
