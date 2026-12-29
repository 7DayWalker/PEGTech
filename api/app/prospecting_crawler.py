"""Bounded, robots-aware fetcher for staff-triggered public-page inspection.

This module uses only Python's standard library. Flexible business discovery
may queue safe public HTTPS pages from search results without prior host
approval; an approved-host-only mode remains available. Fetches require the
API-level crawl switch, check robots.txt first, and reject redirects and
non-public IP destinations. Page content is parsed in memory and discarded
after minimal audit metadata and explicitly published business/contact facts
are saved for human review.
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
_PUBLIC_TEXT_PHONE_RE = re.compile(r"(?<!\w)\+?\d[\d\s()./-]{6,}\d(?!\w)")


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
    """A named staff contact with an explicitly published business/work detail."""
    email: Optional[str] = None
    phone: Optional[str] = None
    full_name: Optional[str] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    company_domain: Optional[str] = None
    profile_url: Optional[str] = None


@dataclass(frozen=True)
class ParsedBusiness:
    """Business facts explicitly present in schema.org page markup."""
    company_name: str
    website_url: Optional[str] = None
    company_domain: Optional[str] = None
    description: Optional[str] = None
    industry: Optional[str] = None
    city: Optional[str] = None
    region: Optional[str] = None
    country_code: Optional[str] = None
    business_email: Optional[str] = None
    business_phone: Optional[str] = None


@dataclass(frozen=True)
class ParsedPage:
    title: Optional[str]
    businesses: list[ParsedBusiness]
    contacts: list[PageContact]
    content_sha256: str
    description: Optional[str] = None
    evidence_text: Optional[str] = None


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
        raise CrawlError("The public source hostname could not be resolved.") from exc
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
        raise CrawlError("The source hostname has no usable public address.")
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
        raise CrawlPolicyError("Only HTTPS pages on the standard web port are supported.")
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
        self.site_name: Optional[str] = None
        self.mailto_values: list[str] = []
        self.tel_values: list[str] = []
        self.jsonld_parts: list[str] = []
        self._active_jsonld: Optional[list[str]] = None
        self._ignore_depth = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        values = {key.lower(): (value or "") for key, value in attrs}
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            meta_name = values.get("name", "").lower()
            prop = values.get("property", "").lower()
            content = values.get("content", "").strip()
            if meta_name in {"description", "og:description"} or prop == "og:description":
                self.description = self.description or content or None
            if prop == "og:site_name":
                self.site_name = self.site_name or content or None
        if tag == "a":
            href = values.get("href", "").strip()
            lowered = href.lower()
            if lowered.startswith("mailto:"):
                mailto = href[7:].split("?", 1)[0].strip()
                if mailto:
                    self.mailto_values.append(unquote(mailto))
            elif lowered.startswith("tel:"):
                telephone = href[4:].split("?", 1)[0].strip()
                if telephone:
                    self.tel_values.append(unquote(telephone))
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


_GENERIC_MAILBOX_NAMES = {
    "info", "hello", "contact", "office", "sales", "support", "admin", "enquiries",
    "inquiries", "booking", "bookings", "appointments", "team", "service", "customerservice",
}
_WORK_CONTACT_TYPES = {"work", "business", "office", "sales", "customer service", "appointments", "bookings", "general enquiries"}
_PERSONAL_MAIL_HOSTS = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "outlook.com", "hotmail.com",
    "live.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com",
}
_BUSINESS_SCHEMA_TYPES = {
    "organization", "localbusiness", "store", "corporation", "professionalservice", "foodestablishment",
    "restaurant", "dentist", "medicalclinic", "barbershop", "beautysalon", "homeandconstructionbusiness",
}


def _type_names(item: dict[str, Any]) -> set[str]:
    return {str(value).lower().rsplit("/", 1)[-1].replace("_", "") for value in _as_list(item.get("@type", []))}


def _is_business_schema(item: dict[str, Any]) -> bool:
    types = _type_names(item)
    return any(
        type_name in _BUSINESS_SCHEMA_TYPES
        or type_name.endswith("organization")
        or type_name.endswith("business")
        for type_name in types
    )


def _normal_phone(value: Any) -> Optional[str]:
    if not isinstance(value, (str, int)):
        return None
    raw = str(value).strip()
    raw = re.sub(r"(?i)\s*(?:ext\.?|extension|x)\s*\d+.*$", "", raw)
    cleaned = re.sub(r"[^0-9+()./ -]", "", raw).strip()
    digits = re.sub(r"\D", "", cleaned)
    if not 7 <= len(digits) <= 15:
        return None
    return cleaned[:40] or None


def _safe_https_url(value: Any) -> Optional[str]:
    if not isinstance(value, str) or len(value) > 1000:
        return None
    try:
        parts = urlsplit(value.strip())
        hostname = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        port = parts.port
    except (UnicodeError, ValueError):
        return None
    if parts.scheme.lower() != "https" or not hostname or parts.username or parts.password or port not in (None, 443):
        return None
    if any(char in value for char in ("\r", "\n")):
        return None
    return value.strip().split("#", 1)[0]


def _domain(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        parts = urlsplit(value if "://" in value else f"https://{value}")
        return (parts.hostname or "").encode("idna").decode("ascii").lower().removeprefix("www.").rstrip(".") or None
    except (UnicodeError, ValueError):
        return None


def _plain_text(value: Any, limit: int = 1000) -> Optional[str]:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned[:limit] or None


def _address_parts(value: Any) -> tuple[Optional[str], Optional[str], Optional[str]]:
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, dict):
        return None, None, None
    country = value.get("addressCountry")
    if isinstance(country, dict):
        country = country.get("name") or country.get("identifier")
    city = _plain_text(value.get("addressLocality"), 120)
    region = _plain_text(value.get("addressRegion"), 120)
    country_code: Optional[str] = None
    if isinstance(country, str):
        candidate = country.strip().upper()
        country_code = candidate if re.fullmatch(r"[A-Z]{2}", candidate) else None
    return city, region, country_code


def _generic_mailbox(email: Optional[str]) -> bool:
    if not email or "@" not in email:
        return False
    local = email.split("@", 1)[0].casefold().split("+", 1)[0]
    return re.sub(r"[^a-z0-9]", "", local) in _GENERIC_MAILBOX_NAMES


def _work_contact_email(email: Optional[str], company_domain: Optional[str], *, works_for: bool) -> bool:
    if not email or _generic_mailbox(email):
        return False
    email_domain = email.rsplit("@", 1)[-1].casefold()
    if company_domain and email_domain == company_domain.casefold():
        return True
    return works_for and email_domain not in _PERSONAL_MAIL_HOSTS


def _looks_like_person_name(value: Optional[str]) -> bool:
    if not value:
        return False
    normalized = " ".join(value.split())
    if len(normalized) < 3 or len(normalized) > 200:
        return False
    if re.search(r"(?i)\b(customer service|sales team|office|contact|support|appointments|general enquiries)\b", normalized):
        return False
    return len(re.findall(r"[A-Za-z][A-Za-z'’.-]*", normalized)) >= 2


def _jsonld_businesses_and_people(
    raw_blocks: list[str], *, page_url: Optional[str], source_type: str,
) -> tuple[list[ParsedBusiness], list[PageContact], Optional[str]]:
    entities: list[dict[str, Any]] = []
    for raw in raw_blocks[:20]:
        if len(raw) > 200_000:
            continue
        try:
            decoded = json.loads(raw)
        except (json.JSONDecodeError, RecursionError):
            continue
        entities.extend(item for item in _walk_jsonld(decoded) if isinstance(item, dict))

    # A nested worksFor Organization is only a relationship label, not enough
    # evidence to create a company record by itself. A separately declared
    # business entity (for example, another @graph node) can still be staged.
    works_for_object_ids: set[int] = set()
    works_for_refs: set[str] = set()
    for entity in entities:
        if "person" not in _type_names(entity):
            continue
        for works_for in _as_list(entity.get("worksFor")):
            if isinstance(works_for, dict):
                works_for_object_ids.add(id(works_for))
                ref = works_for.get("@id")
                if isinstance(ref, str) and ref.strip():
                    works_for_refs.add(ref.strip())

    page_host = _domain(page_url)
    businesses_by_key: dict[str, ParsedBusiness] = {}
    organization_name: Optional[str] = None
    org_domain: Optional[str] = None
    for item in entities:
        item_ref = item.get("@id")
        if id(item) in works_for_object_ids or (isinstance(item_ref, str) and item_ref.strip() in works_for_refs):
            continue
        if not _is_business_schema(item):
            continue
        name = _plain_text(item.get("name"), 255)
        if not name:
            continue
        raw_url = item.get("url")
        if isinstance(raw_url, dict):
            raw_url = raw_url.get("url")
        website_url = _safe_https_url(raw_url)
        website_domain = _domain(website_url)
        if source_type == "official_business_website" and (not website_domain or website_domain == page_host):
            website_url = website_url or (urlsplit(page_url).scheme + "://" + urlsplit(page_url).netloc if page_url else None)
            website_domain = page_host or website_domain
        elif website_domain == page_host:
            # Directory/listing URLs identify the publisher, not the listed business's own domain.
            website_url = None
            website_domain = None
        if not organization_name:
            organization_name = name
            org_domain = website_domain
        telephone = _normal_phone(item.get("telephone"))
        raw_email = item.get("email")
        if isinstance(raw_email, list):
            raw_email = raw_email[0] if raw_email else None
        company_email = _normal_email(str(raw_email).removeprefix("mailto:")) if raw_email else None
        address = item.get("address")
        city, region, country_code = _address_parts(address)
        raw_types = [str(value).rsplit("/", 1)[-1] for value in _as_list(item.get("@type", []))]
        industry = next((value[:160] for value in raw_types if value.casefold() not in {"organization", "localbusiness"}), None)
        description = _plain_text(item.get("description"), 1000)
        key = website_domain or f"name:{name.casefold()}"
        business = ParsedBusiness(
            company_name=name,
            website_url=website_url,
            company_domain=website_domain,
            description=description,
            industry=industry,
            city=city,
            region=region,
            country_code=country_code,
            business_email=company_email,
            business_phone=telephone,
        )
        existing = businesses_by_key.get(key)
        if existing:
            business = ParsedBusiness(
                company_name=existing.company_name,
                website_url=existing.website_url or business.website_url,
                company_domain=existing.company_domain or business.company_domain,
                description=existing.description or business.description,
                industry=existing.industry or business.industry,
                city=existing.city or business.city,
                region=existing.region or business.region,
                country_code=existing.country_code or business.country_code,
                business_email=existing.business_email or business.business_email,
                business_phone=existing.business_phone or business.business_phone,
            )
        businesses_by_key[key] = business

    if not org_domain:
        org_domain = page_host if source_type == "official_business_website" else None
    contacts_by_key: dict[str, PageContact] = {}
    for item in entities:
        types = _type_names(item)
        if "person" in types:
            raw_name = item.get("name")
            name = _plain_text(raw_name, 200)
            if not _looks_like_person_name(name):
                continue
            works_for = item.get("worksFor")
            if isinstance(works_for, list):
                works_for = works_for[0] if works_for else None
            company_name = _plain_text(works_for.get("name"), 255) if isinstance(works_for, dict) else organization_name
            raw_email = item.get("email")
            if isinstance(raw_email, list):
                raw_email = raw_email[0] if raw_email else None
            email = _normal_email(str(raw_email).removeprefix("mailto:")) if raw_email else None
            person_company_domain = org_domain
            if isinstance(works_for, dict):
                works_for_url = works_for.get("url") if isinstance(works_for.get("url"), str) else None
                person_company_domain = _domain(works_for_url) or person_company_domain
            has_work_relation = isinstance(works_for, dict) or bool(organization_name)
            if not _work_contact_email(email, person_company_domain, works_for=has_work_relation):
                email = None
            contact_type_values = item.get("contactType") or item.get("contactPoint")
            if isinstance(contact_type_values, dict):
                contact_type_values = contact_type_values.get("contactType")
            contact_type = " ".join(str(value) for value in _as_list(contact_type_values)).casefold()
            work_labeled = any(label in contact_type for label in _WORK_CONTACT_TYPES)
            phone = _normal_phone(item.get("telephone")) if work_labeled else None
            if not email and not phone:
                continue
            contact = PageContact(
                email=email,
                phone=phone,
                full_name=name,
                job_title=_plain_text(item.get("jobTitle"), 255),
                company_name=company_name,
                company_domain=person_company_domain,
                profile_url=None,
            )
            contacts_by_key[email or phone or name.casefold()] = contact
            continue

        if not isinstance(item.get("contactType"), (str, list)):
            continue
        contact_type = " ".join(str(value) for value in _as_list(item.get("contactType"))).casefold()
        if not any(label in contact_type for label in _WORK_CONTACT_TYPES):
            continue
        name = _plain_text(item.get("name"), 200)
        raw_email = item.get("email")
        email = _normal_email(str(raw_email).removeprefix("mailto:")) if isinstance(raw_email, str) else None
        phone = _normal_phone(item.get("telephone"))
        if name and _looks_like_person_name(name) and (email or phone):
            contacts_by_key[email or phone or name.casefold()] = PageContact(
                email=email,
                phone=phone,
                full_name=name,
                job_title=_plain_text(item.get("jobTitle"), 255),
                company_name=organization_name,
                company_domain=org_domain,
                profile_url=None,
            )
        elif businesses_by_key:
            first_key = next(iter(businesses_by_key))
            business = businesses_by_key[first_key]
            businesses_by_key[first_key] = ParsedBusiness(
                company_name=business.company_name,
                website_url=business.website_url,
                company_domain=business.company_domain,
                description=business.description,
                industry=business.industry,
                city=business.city,
                region=business.region,
                country_code=business.country_code,
                business_email=business.business_email or email,
                business_phone=business.business_phone or phone,
            )

    return list(businesses_by_key.values())[:50], list(contacts_by_key.values())[:MAX_EMAILS_PER_PAGE], organization_name


def parse_html_page(
    body: bytes,
    content_type: str,
    *,
    page_url: Optional[str] = None,
    source_type: str = "public_business_directory",
) -> ParsedPage:
    """Extract structured business data and only explicitly published work contacts."""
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
        # Malformed source markup must not abort a bounded batch.
        pass

    title = " ".join(" ".join(parser.title_parts).split())[:500] or None
    businesses, contacts, organization_name = _jsonld_businesses_and_people(
        parser.jsonld_parts, page_url=page_url, source_type=source_type,
    )
    title = title or organization_name or _plain_text(parser.site_name, 500)

    # Published role mailboxes are business-level contact points, never people.
    visible_emails: set[str] = set()
    for candidate in parser.mailto_values + _EMAIL_RE.findall(" ".join(parser.text_parts)):
        normalized = _normal_email(candidate)
        if normalized and _generic_mailbox(normalized):
            visible_emails.add(normalized)
        if len(visible_emails) >= MAX_EMAILS_PER_PAGE:
            break
    tel_candidates = [_normal_phone(value) for value in parser.tel_values]
    tel_candidates = list(dict.fromkeys(value for value in tel_candidates if value))
    if len(businesses) == 1:
        business = businesses[0]
        businesses[0] = ParsedBusiness(
            company_name=business.company_name,
            website_url=business.website_url,
            company_domain=business.company_domain,
            description=business.description or _plain_text(parser.description, 1000),
            industry=business.industry,
            city=business.city,
            region=business.region,
            country_code=business.country_code,
            business_email=business.business_email or (sorted(visible_emails)[0] if visible_emails else None),
            business_phone=business.business_phone or (tel_candidates[0] if tel_candidates else None),
        )
    # Keep only a short transient evidence excerpt for deterministic offer-fit
    # triage. It is never saved as a page dump. Remove structured contact names
    # and explicit email/phone strings before the excerpt is handed to triage.
    evidence_text = " ".join(parser.text_parts)
    evidence_text = _EMAIL_RE.sub("[email redacted]", evidence_text)
    evidence_text = _PUBLIC_TEXT_PHONE_RE.sub("[phone redacted]", evidence_text)
    for contact in contacts:
        if contact.full_name and len(contact.full_name) >= 3:
            evidence_text = re.sub(re.escape(contact.full_name), "[contact name redacted]", evidence_text, flags=re.I)
    evidence_text = " ".join(evidence_text.split())[:6000] or None

    return ParsedPage(
        title=title,
        businesses=businesses,
        contacts=contacts,
        content_sha256=sha256(body).hexdigest(),
        description=_plain_text(parser.description, 1200),
        evidence_text=evidence_text,
    )


def _is_sensitive_query_key(value: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", value.casefold())
    return normalized in _SENSITIVE_QUERY_KEYS


def validate_explicit_page_url(url: str, expected_hostname: str) -> str:
    """Canonicalize a staff-selected URL and bind it to the exact expected host."""
    hostname, _target = _request_target(url)
    try:
        parts = urlsplit(url)
        input_host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        port = parts.port
    except (UnicodeError, ValueError) as exc:
        raise CrawlPolicyError("A submitted page URL is malformed.") from exc
    expected_hostname = expected_hostname.encode("idna").decode("ascii").lower().rstrip(".")
    if hostname != expected_hostname or port not in (None, 443):
        raise CrawlPolicyError("Every page URL must use the exact HTTPS hostname associated with its source.")
    if input_host != hostname:
        raise CrawlPolicyError("The submitted URL hostname did not normalize safely.")
    if any(_is_sensitive_query_key(key) for key, _value in parse_qsl(parts.query, keep_blank_values=True)):
        raise CrawlPolicyError("Page URLs cannot include secret, personal-data, or search query parameters.")
    return parts.geturl()
