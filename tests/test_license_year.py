from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

COPYRIGHT_RX = re.compile(
    r"\bCopyright\b(?:\s*(?:\(c\)|\u00a9))?\s*(\d{4})(?:\s*[-\u2013]\s*(\d{4}))?",
    re.IGNORECASE,
)


def _extract_effective_year(text: str) -> tuple[int, int] | None:
    for line in text.splitlines():
        match = COPYRIGHT_RX.search(line)
        if match:
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else start
            return start, end
    return None


def _is_year_current(start: int, end: int, as_of: dt.date) -> bool:
    if end < start:
        return False
    max_year = as_of.year + 1 if as_of.month == 12 else as_of.year
    return as_of.year <= end <= max_year


def test_license_copyright_year_is_current() -> None:
    license_path = Path(__file__).resolve().parents[1] / "LICENSE"
    assert license_path.is_file(), "LICENSE file missing at repository root"
    parsed = _extract_effective_year(license_path.read_text(encoding="utf-8-sig"))
    assert parsed is not None, "LICENSE has no parseable copyright year notice"
    start, end = parsed
    today = dt.datetime.now(dt.timezone.utc).date()
    assert _is_year_current(start, end, today), (
        f"LICENSE copyright year {end} is out of date for {today.isoformat()}; update LICENSE to {today.year}"
    )


def test_license_year_window_rules() -> None:
    assert _is_year_current(2027, 2027, dt.date(2026, 12, 29))
    assert _is_year_current(2027, 2027, dt.date(2027, 1, 1))
    assert _is_year_current(2026, 2027, dt.date(2027, 6, 15))
    assert not _is_year_current(2027, 2027, dt.date(2028, 1, 1))
    assert not _is_year_current(2028, 2028, dt.date(2027, 6, 1))
    assert not _is_year_current(2028, 2027, dt.date(2027, 6, 1))
