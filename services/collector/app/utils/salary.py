from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class SalaryRange:
    min: Optional[float]
    max: Optional[float]
    currency: Optional[str]  # "USD", "EUR", ...
    period: Optional[str]  # "year", "hour"
    raw: str
    source: str  # "jsonld" | "regex"


_CURRENCY = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
}

# Examples handled:
# "$114,000 - $228,000"
# "$55 - $70 per hour"
# "$130k–$150k"
# "USD 120,000 - 150,000"
_RE_RANGE = re.compile(
    r"""
    (?P<cur>\$|€|£|USD|EUR|GBP)?\s*
    (?P<min>\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)(?P<min_k>k|K)?\s*
    (?:-|–|—|to)\s*
    (?P<cur2>\$|€|£|USD|EUR|GBP)?\s*
    (?P<max>\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)(?P<max_k>k|K)?
    """,
    re.VERBOSE,
)

_RE_PERIOD = re.compile(r"\b(per\s+hour|hourly|per\s+year|annually|yearly)\b", re.I)


def _to_number(n: str, has_k: bool) -> float:
    v = float(n.replace(",", ""))
    return v * 1000 if has_k else v


def _period_from_text(text: str) -> Optional[str]:
    m = _RE_PERIOD.search(text)
    if not m:
        return None
    t = m.group(1).lower()
    if "hour" in t:
        return "hour"
    if "year" in t or "annual" in t:
        return "year"
    return None


def parse_salary_from_text(text: str) -> Optional[SalaryRange]:
    """
    Regex-based salary parser for common ranges found in job detail pages.

    Returns SalaryRange or None if no range found.
    """
    if not text:
        return None

    m = _RE_RANGE.search(text)
    if not m:
        return None

    cur = (m.group("cur") or m.group("cur2") or "").strip()
    currency = _CURRENCY.get(cur, cur if cur in ("USD", "EUR", "GBP") else None)

    min_val = _to_number(m.group("min"), bool(m.group("min_k")))
    max_val = _to_number(m.group("max"), bool(m.group("max_k")))

    period = _period_from_text(text) or "year"  # default to year if unclear

    return SalaryRange(
        min=min_val,
        max=max_val,
        currency=currency,
        period=period,
        raw=text.strip(),
        source="regex",
    )
