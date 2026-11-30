"""Shared phone-number comparison + formatting helpers.

Used both by the WhatsApp webhook (matching an inbound wa_id to an
existing Lead) and by the bulk lead-import feature (deduping newly
uploaded rows against existing leads) — phone numbers in the wild show up
in a dozen inconsistent formats (+234..., 234..., 0-prefixed local format,
spaces/dashes), so comparisons are done on the last 10 digits only.
"""


def normalize_phone(raw: str | None) -> str:
    if not raw:
        return ""
    return "".join(ch for ch in raw if ch.isdigit())


def phones_match(a: str | None, b: str | None) -> bool:
    da, db_ = normalize_phone(a), normalize_phone(b)
    if len(da) < 7 or len(db_) < 7:
        return False
    return da[-10:] == db_[-10:]


# ISO-3166 alpha-2 (as stored on Lead.country) -> international calling
# code. Covers PEGTech's actual lead markets; extend as new geographies
# get scraped/imported. Used only to turn a phone number stored in local
# format (the overwhelmingly common case for scraped/CSV-imported leads —
# lead_import.py never normalizes this) into the E.164 shape WhatsApp's
# Cloud API expects before a send. Sending a number without a country
# code either gets rejected outright or, per Meta's own docs, gets
# silently interpreted using *our* WhatsApp number's country code instead
# — which reaches nobody and comes back as error 131026 "Message
# Undeliverable" with no indication it was a formatting problem.
DIAL_CODES = {
    "US": "1", "CA": "1",
    "NG": "234", "GH": "233", "KE": "254", "ZA": "27", "EG": "20",
    "GB": "44", "IE": "353",
    "AU": "61", "NZ": "64",
    "IN": "91", "PK": "92",
    "DE": "49", "FR": "33", "ES": "34", "IT": "39", "NL": "31",
}


def to_e164(raw: str | None, country: str | None = None) -> str | None:
    """Best-effort conversion to E.164 (+<countrycode><number>, digits
    only) right before a number goes out over the wire. Leaves an
    already-"+"-prefixed number alone (beyond stripping stray
    spaces/dashes) on the assumption whoever entered it got the country
    code right; only local-format numbers get a code prepended, based on
    `country` (defaults to "US", matching Lead.country's own default)."""
    if not raw:
        return raw
    raw = raw.strip()
    if raw.startswith("+"):
        digits = "".join(ch for ch in raw if ch.isdigit())
        return f"+{digits}" if digits else raw

    digits = "".join(ch for ch in raw if ch.isdigit())
    if not digits:
        return raw

    dial = DIAL_CODES.get((country or "US").upper(), "1")

    # Already looks like it includes the country code, just missing the
    # leading "+" — don't double it up.
    if digits.startswith(dial) and len(digits) - len(dial) >= 7:
        return f"+{digits}"

    if dial == "1":
        # NANP numbers are written as 10 digits with no trunk prefix.
        if len(digits) == 10:
            return f"+1{digits}"
        return f"+{digits}"

    # Most other countries write local numbers with a leading trunk "0"
    # that's dropped and replaced by the country code when dialing
    # internationally (ITU E.123).
    local = digits[1:] if digits.startswith("0") else digits
    return f"+{dial}{local}"
