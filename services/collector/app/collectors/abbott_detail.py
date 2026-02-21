from __future__ import annotations

import re
import requests
from typing import Optional, Tuple
from ..utils.salary import SalaryRange, parse_salary_from_text
from .jsonld import extract_jsonld_objects, find_jobposting


def fetch_abbott_job_details(url: str) -> tuple[str, str, str, Optional[str]]:
    """
    Fetch Abbott branded job page and extract:
    - title
    - location
    - description
    - salary (if we can find a range)
    """
    r = requests.get(
        url,
        timeout=30,
        headers={
            "User-Agent": "Pinglet/0.1 (+local dev)",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    r.raise_for_status()
    html = r.text

    # 1) Try JSON-LD JobPosting first (most robust)
    jobposting = find_jobposting(extract_jsonld_objects(html))
    if jobposting:
        title = jobposting.get("title") or "Unknown"
        desc = jobposting.get("description") or ""
        # location structure varies; try common patterns
        loc = "Unknown"
        job_loc = jobposting.get("jobLocation")
        if isinstance(job_loc, dict):
            addr = job_loc.get("address") or {}
            if isinstance(addr, dict):
                loc = (
                    ", ".join(
                        [
                            p
                            for p in [
                                addr.get("addressLocality"),
                                addr.get("addressRegion"),
                                addr.get("addressCountry"),
                            ]
                            if p
                        ]
                    )
                    or "Unknown"
                )
        elif isinstance(job_loc, list) and job_loc and isinstance(job_loc[0], dict):
            addr = job_loc[0].get("address") or {}
            if isinstance(addr, dict):
                loc = (
                    ", ".join(
                        [
                            p
                            for p in [
                                addr.get("addressLocality"),
                                addr.get("addressRegion"),
                                addr.get("addressCountry"),
                            ]
                            if p
                        ]
                    )
                    or "Unknown"
                )

        # Prefer JSON-LD baseSalary when available
        try:
            s = _try_parse_jsonld_salary(html)
            if s:
                salary = s.raw if s.raw else f"{s.min} - {s.max} {s.currency or ''}".strip()
            else:
                salary = _extract_salary_from_text(html)
        except Exception:
            salary = _extract_salary_from_text(html)
        return title, loc, _strip_html(desc), salary

    # 2) Fallback: best-effort HTML text extraction
    title = _extract_title_fallback(html)
    loc = _extract_location_fallback(html)
    desc = _extract_description_fallback(html)
    salary = _extract_salary_from_text(html)
    return title, loc, desc, salary


def _strip_html(s: str) -> str:
    return re.sub(r"<[^>]+>", " ", s).strip()


def _extract_salary_from_text(html: str) -> Optional[str]:
    # Abbott pages often show pay ranges like "$114,000 - $228,000"
    m = re.search(r"\$\s?\d[\d,]*\s*[-–]\s*\$\s?\d[\d,]*", html)
    if m:
        print(f"Extracted salary: {m.group(0)}")
        return m.group(0)

    # Fallback to the shared parser which also handles single-value formats
    try:
        parsed = parse_salary_from_text(html)
        if parsed:
            print(f"Extracted salary (parsed): {parsed.raw}")
            return parsed.raw
    except Exception:
        pass

    print("Extracted salary: None")
    return None


def _extract_title_fallback(html: str) -> str:
    # Very basic: <title>…</title>
    m = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if m:
        t = re.sub(r"\s+", " ", m.group(1)).strip()
        # Often "Senior Front-End Developer - Abbott" etc.
        return t.split(" - ")[0]
    return "Unknown"


def _extract_location_fallback(html: str) -> str:
    # Best-effort: look for common tokens
    for pat in [
        r"United States[^<]{0,80}",
        r"California[^<]{0,80}",
    ]:
        m = re.search(pat, html, re.IGNORECASE)
        if m:
            return re.sub(r"\s+", " ", m.group(0)).strip()
    return "Unknown"


def _extract_description_fallback(html: str) -> str:
    # Last resort: no heavy parsing here
    return ""

_JSONLD_RE = re.compile(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.DOTALL | re.I)


def _try_parse_jsonld_salary(html: str) -> Optional[SalaryRange]:
    """
    Attempts to parse Schema.org JobPosting JSON-LD if present.
    Many sites include baseSalary in JSON-LD, but not always.
    """
    for m in _JSONLD_RE.finditer(html):
        raw = m.group(1).strip()
        try:
            data = json.loads(raw)
        except Exception:
            continue

        # Sometimes it's a list of JSON-LD blocks
        blocks = data if isinstance(data, list) else [data]
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if (b.get("@type") or "").lower() != "jobposting":
                continue

            base = b.get("baseSalary")
            if not isinstance(base, dict):
                continue

            currency = base.get("currency") or "USD"
            value = base.get("value")

            # value might be a number or a dict (QuantitativeValue)
            if isinstance(value, (int, float)):
                return SalaryRange(min=float(value), max=float(value), currency=currency, period="year", raw=raw, source="jsonld")

            if isinstance(value, dict):
                minv = value.get("minValue")
                maxv = value.get("maxValue")
                unit = value.get("unitText")  # "YEAR", "HOUR"
                period = None
                if isinstance(unit, str):
                    u = unit.lower()
                    if "hour" in u:
                        period = "hour"
                    elif "year" in u:
                        period = "year"

                if isinstance(minv, (int, float)) or isinstance(maxv, (int, float)):
                    return SalaryRange(
                        min=float(minv) if isinstance(minv, (int, float)) else None,
                        max=float(maxv) if isinstance(maxv, (int, float)) else None,
                        currency=currency,
                        period=period or "year",
                        raw=raw,
                        source="jsonld",
                    )

    return None


def fetch_salary_for_job_id(job_id: str) -> Optional[SalaryRange]:
    """
    Fetch Abbott public job page and extract salary.
    """
    url = f"https://www.jobs.abbott/us/en/job/{job_id}/"
    r = requests.get(
        url,
        timeout=30,
        headers={
            "User-Agent": "Pinglet/0.1 (+local dev)",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    r.raise_for_status()
    html = r.text

    # 1) Prefer JSON-LD
    s = _try_parse_jsonld_salary(html)
    if s:
        return s

    # 2) Fallback to regex over visible page text
    # NOTE: crude but effective in v1.
    return parse_salary_from_text(html)
