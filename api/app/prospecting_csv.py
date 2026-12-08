"""Strict, bounded CSV parsing for the internal prospecting import workflow."""
from __future__ import annotations

import csv
from dataclasses import dataclass
import io
from typing import Any

from pydantic import ValidationError

from app.schemas import ProspectingCSVImportRow


MAX_PROSPECTING_CSV_BYTES = 1_000_000
MAX_PROSPECTING_CSV_ROWS = 250
PROSPECTING_CSV_COLUMNS = (
    "record_type",
    "company_name",
    "company_domain",
    "website_url",
    "industry",
    "description",
    "city",
    "region",
    "country_code",
    "person_name",
    "job_title",
    "email",
    "email_publication_confirmed",
    "email_source_url",
    "profile_url",
    "source_url",
    "source_evidence",
    "segment_slug",
)


class ProspectingCSVFileError(ValueError):
    """A file-level CSV problem that prevents row-by-row review."""


@dataclass(frozen=True)
class ParsedProspectingCSVRow:
    row_number: int
    payload: ProspectingCSVImportRow


@dataclass(frozen=True)
class ProspectingCSVRowIssue:
    row_number: int
    messages: list[str]


@dataclass(frozen=True)
class ProspectingCSVParseResult:
    rows: list[ParsedProspectingCSVRow]
    issues: list[ProspectingCSVRowIssue]
    total_rows: int


def parse_prospecting_csv(data: bytes) -> ProspectingCSVParseResult:
    """Parse UTF-8 CSV with a strict allow-list; never persist or log file data."""
    if len(data) > MAX_PROSPECTING_CSV_BYTES:
        raise ProspectingCSVFileError("CSV file exceeds the 1 MB import limit.")
    if not data:
        raise ProspectingCSVFileError("Choose a non-empty CSV file.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ProspectingCSVFileError("CSV must be UTF-8 encoded.") from exc
    if "\x00" in text:
        raise ProspectingCSVFileError("CSV cannot contain null bytes.")

    stream = io.StringIO(text, newline="")
    try:
        reader = csv.DictReader(stream, restkey="__extra_columns__", restval=None, strict=True)
        raw_headers = reader.fieldnames
        if not raw_headers:
            raise ProspectingCSVFileError("CSV is missing its header row.")
        headers = [str(header or "").strip().casefold() for header in raw_headers]
        if any(not header for header in headers):
            raise ProspectingCSVFileError("CSV contains a blank column name.")
        if len(headers) != len(set(headers)):
            raise ProspectingCSVFileError("CSV contains duplicate column names.")
        unknown = sorted(set(headers) - set(PROSPECTING_CSV_COLUMNS))
        if unknown:
            raise ProspectingCSVFileError("CSV contains unsupported columns: " + ", ".join(unknown))
        required = {"record_type", "source_url", "source_evidence"}
        missing = sorted(required - set(headers))
        if missing:
            raise ProspectingCSVFileError("CSV is missing required columns: " + ", ".join(missing))

        rows: list[ParsedProspectingCSVRow] = []
        issues: list[ProspectingCSVRowIssue] = []
        total_rows = 0
        for row_number, raw_row in enumerate(reader, start=2):
            if raw_row is None:
                continue
            extra = raw_row.pop("__extra_columns__", None)
            normalized: dict[str, Any] = {
                str(key).strip().casefold(): value
                for key, value in raw_row.items()
                if key is not None
            }
            if extra is not None:
                total_rows += 1
                if total_rows > MAX_PROSPECTING_CSV_ROWS:
                    raise ProspectingCSVFileError(f"CSV exceeds the {MAX_PROSPECTING_CSV_ROWS}-row limit.")
                issues.append(ProspectingCSVRowIssue(row_number, ["Row has more values than the CSV header."]))
                continue
            if not any(isinstance(value, str) and value.strip() for value in normalized.values()):
                continue
            total_rows += 1
            if total_rows > MAX_PROSPECTING_CSV_ROWS:
                raise ProspectingCSVFileError(f"CSV exceeds the {MAX_PROSPECTING_CSV_ROWS}-row limit.")
            try:
                payload = ProspectingCSVImportRow.model_validate(normalized)
            except ValidationError as exc:
                messages = []
                for error in exc.errors(include_input=False):
                    location = ".".join(str(part) for part in error.get("loc", ()) if part != "__root__")
                    message = error.get("msg", "Invalid value.")
                    messages.append(f"{location}: {message}" if location else message)
                issues.append(ProspectingCSVRowIssue(row_number, messages or ["Row is invalid."]))
                continue
            rows.append(ParsedProspectingCSVRow(row_number, payload))
    except csv.Error as exc:
        raise ProspectingCSVFileError("CSV quoting or row structure is malformed.") from exc

    if total_rows == 0:
        raise ProspectingCSVFileError("CSV contains a header but no data rows.")
    return ProspectingCSVParseResult(rows=rows, issues=issues, total_rows=total_rows)
