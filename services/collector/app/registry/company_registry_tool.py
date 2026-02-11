from __future__ import annotations

import csv
import re
import time
import json
import hashlib
from dataclasses import dataclass, asdict
from typing import Optional, Iterable, Dict, List, Tuple
from urllib.parse import urlparse, urljoin

import requests


# -------------------------
# Config
# -------------------------

DEFAULT_HEADERS = {
    "User-Agent": "PingletCompanyRegistryBot/1.0 (+https://example.invalid; contact: you@example.invalid)"
}

LA_METRO_CITIES = {
    "los angeles",
    "santa monica",
    "el segundo",
    "playa vista",
    "pasadena",
    "irvine",
    "culver city",
    "burbank",
    "glendale",
    "long beach",
    "manhattan beach",
    "venice",
}

REMOTE_KEYWORDS = [
    "remote",
    "work from home",
    "distributed",
    "anywhere",
    "fully remote",
    "remote-first",
    "telecommute",
    "location flexible",
]

# Simple ATS URL patterns (deterministic)
ATS_URL_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("greenhouse", re.compile(r"^https?://boards\.greenhouse\.io/([^/?#]+)", re.I)),
    ("lever", re.compile(r"^https?://jobs\.lever\.co/([^/?#]+)", re.I)),
    ("ashby", re.compile(r"^https?://jobs\.ashbyhq\.com/([^/?#]+)", re.I)),
    ("workable", re.compile(r"^https?://apply\.workable\.com/([^/?#]+)", re.I)),
    (
        "smartrecruiters",
        re.compile(r"^https?://www\.smartrecruiters\.com/([^/?#]+)", re.I),
    ),
]

# HTML fingerprints for ATS detection when URL isn't obvious
ATS_HTML_FINGERPRINTS: List[Tuple[str, re.Pattern]] = [
    (
        "greenhouse",
        re.compile(r"greenhouse\.io|data-greenhouse|boards\.greenhouse\.io", re.I),
    ),
    ("lever", re.compile(r"lever\.co|jobs\.lever\.co|lever\.jobs", re.I)),
    ("ashby", re.compile(r"ashbyhq\.com|jobs\.ashbyhq\.com", re.I)),
    ("workable", re.compile(r"workable\.com|apply\.workable\.com", re.I)),
    ("icims", re.compile(r"icims\.com|icims\.net|iCIMS", re.I)),
    ("taleo", re.compile(r"taleo\.net|Taleo", re.I)),
]


@dataclass
class CompanyRow:
    id: str
    name: str
    homepage: str
    careers_url: str
    ats_type: str
    ats_slug: str
    country: str
    region: str
    city: str
    remote_policy: str
    industry: str
    stage: str
    priority_weight: str
    notes: str = ""


def stable_id(name: str, homepage: str) -> str:
    base = (name.strip().lower() + "|" + homepage.strip().lower()).encode("utf-8")
    h = hashlib.sha1(base).hexdigest()[:12]
    return f"co-{h}"


def fetch(url: str, timeout: int = 15) -> Optional[str]:
    try:
        resp = requests.get(
            url, headers=DEFAULT_HEADERS, timeout=timeout, allow_redirects=True
        )
        if resp.status_code >= 400:
            return None
        # Avoid huge responses
        text = resp.text
        return text[:2_000_000]
    except requests.RequestException:
        return None


def detect_ats_from_url(url: str) -> Tuple[str, str]:
    """Return (ats_type, ats_slug) from a known hosted ATS URL pattern."""
    for ats_type, rx in ATS_URL_PATTERNS:
        m = rx.match(url.strip())
        if m:
            return ats_type, m.group(1)
    return "unknown", ""


def detect_ats_from_html(html: str) -> str:
    for ats_type, rx in ATS_HTML_FINGERPRINTS:
        if rx.search(html):
            return ats_type
    return "unknown"


def infer_remote_policy(html: str) -> str:
    if not html:
        return "unknown"
    h = html.lower()
    if any(k in h for k in REMOTE_KEYWORDS):
        return "remote"
    # If explicit hybrid/onsite hints appear, you can expand these lists
    if "hybrid" in h:
        return "hybrid"
    if "on-site" in h or "onsite" in h:
        return "onsite"
    return "unknown"


def compute_priority_weight(
    base: float, city: str, remote_policy: str, ats_type: str, stage: str
) -> float:
    w = base

    # LA Metro boost
    if city and city.strip().lower() in LA_METRO_CITIES:
        w += 0.5

    # Remote boost (remote or unknown both get a small advantage; you said remote-focused)
    if remote_policy == "remote":
        w += 0.2
    elif remote_policy == "unknown":
        w += 0.1

    # Government stable-feed boost
    if ats_type == "government" or stage == "government":
        w += 0.1

    return round(w, 2)


def normalize_row(raw: Dict[str, str]) -> CompanyRow:
    # Fill missing required columns with safe defaults
    name = (raw.get("name") or "").strip()
    homepage = (raw.get("homepage") or "").strip()
    careers_url = (raw.get("careers_url") or "").strip()

    cid = (raw.get("id") or "").strip()
    if not cid:
        cid = stable_id(name or careers_url or homepage, homepage or careers_url)

    return CompanyRow(
        id=cid,
        name=name,
        homepage=homepage,
        careers_url=careers_url,
        ats_type=(raw.get("ats_type") or "unknown").strip(),
        ats_slug=(raw.get("ats_slug") or "").strip(),
        country=(raw.get("country") or "").strip(),
        region=(raw.get("region") or "").strip(),
        city=(raw.get("city") or "").strip(),
        remote_policy=(raw.get("remote_policy") or "unknown").strip(),
        industry=(raw.get("industry") or "").strip(),
        stage=(raw.get("stage") or "").strip(),
        priority_weight=(raw.get("priority_weight") or "1.0").strip(),
        notes=(raw.get("notes") or "").strip(),
    )


def enrich_company(row: CompanyRow, sleep_s: float = 0.15) -> CompanyRow:
    # 1) ATS from URL (cheap & deterministic)
    ats_type, ats_slug = detect_ats_from_url(row.careers_url)
    if row.ats_type in ("", "unknown") and ats_type != "unknown":
        row.ats_type = ats_type
    if not row.ats_slug and ats_slug:
        row.ats_slug = ats_slug

    # 2) Fetch page to detect ATS / remote hints when unknown
    target_url = row.careers_url or row.homepage
    html = fetch(target_url) if target_url else None
    time.sleep(sleep_s)  # be polite

    if html:
        if row.ats_type in ("", "unknown"):
            row.ats_type = detect_ats_from_html(html)

        if row.remote_policy in ("", "unknown"):
            row.remote_policy = infer_remote_policy(html)

    # 3) Priority weight recompute
    try:
        base = float(row.priority_weight or "1.0")
    except ValueError:
        base = 1.0

    row.priority_weight = str(
        compute_priority_weight(
            base=base,
            city=row.city,
            remote_policy=row.remote_policy,
            ats_type=row.ats_type,
            stage=row.stage,
        )
    )

    return row


def load_csv(path: str) -> List[CompanyRow]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [normalize_row(r) for r in reader]


def write_csv(path: str, rows: List[CompanyRow]) -> None:
    # Canonical column order
    fieldnames = [
        "id",
        "name",
        "homepage",
        "careers_url",
        "ats_type",
        "ats_slug",
        "country",
        "region",
        "city",
        "remote_policy",
        "industry",
        "stage",
        "priority_weight",
        "notes",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            d = asdict(r)
            # Ensure all keys exist
            for k in fieldnames:
                d.setdefault(k, "")
            w.writerow({k: d.get(k, "") for k in fieldnames})


def dedupe(rows: List[CompanyRow]) -> List[CompanyRow]:
    seen = set()
    out: List[CompanyRow] = []
    for r in rows:
        key = r.careers_url.strip().lower() or r.homepage.strip().lower() or r.id
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def enrich_registry(in_csv: str, out_csv: str) -> None:
    rows = load_csv(in_csv)
    rows = dedupe(rows)

    enriched: List[CompanyRow] = []
    try:
        for r in rows:
            enriched.append(enrich_company(r))
    except Exception as e:
        print(f"Error enriching company: {e}")

    write_csv(out_csv, enriched)


# -------------------------
# Optional: Discovery via a Search API
# -------------------------


class SearchClient:
    """Pluggable interface. Implement with Bing Web Search or Google CSE."""

    def search(self, query: str, count: int = 50) -> List[str]:
        raise NotImplementedError


class BingWebSearchClient(SearchClient):
    """
    Requires env var BING_API_KEY.
    Endpoint: https://api.bing.microsoft.com/v7.0/search
    """

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.endpoint = "https://api.bing.microsoft.com/v7.0/search"

    def search(self, query: str, count: int = 50) -> List[str]:
        headers = {"Ocp-Apim-Subscription-Key": self.api_key, **DEFAULT_HEADERS}
        params = {"q": query, "count": min(count, 50), "responseFilter": "Webpages"}
        resp = requests.get(self.endpoint, headers=headers, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        urls: List[str] = []
        for item in (data.get("webPages", {}) or {}).get("value", []) or []:
            u = item.get("url")
            if u:
                urls.append(u)
        return urls


def discover_ats_hosts(
    search: SearchClient, queries: Iterable[str], limit_per_query: int = 50
) -> List[CompanyRow]:
    """
    Discovers hosted ATS boards and converts them into CompanyRow entries with ats_type + ats_slug.
    Name/homepage will be unknown initially; you can enrich later (or keep minimal).
    """
    discovered: List[CompanyRow] = []

    for q in queries:
        urls = search.search(q, count=limit_per_query)
        for u in urls:
            ats_type, slug = detect_ats_from_url(u)
            if ats_type == "unknown" or not slug:
                continue

            # Minimal row; you can enrich name/homepage later by fetching the board page
            row = CompanyRow(
                id=stable_id(f"{ats_type}:{slug}", u),
                name=f"{ats_type}:{slug}",
                homepage="",
                careers_url=f"{u}",
                ats_type=ats_type,
                ats_slug=slug,
                country="",
                region="",
                city="",
                remote_policy="unknown",
                industry="",
                stage="",
                priority_weight="1.0",
                notes=f"discovered via query: {q}",
            )
            discovered.append(row)

    return dedupe(discovered)


# -------------------------
# CLI entry
# -------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Pinglet Company Registry Tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_enrich = sub.add_parser("enrich", help="Enrich an existing registry CSV")
    p_enrich.add_argument("--in", dest="in_csv", required=True)
    p_enrich.add_argument("--out", dest="out_csv", required=True)

    p_discover = sub.add_parser(
        "discover_bing", help="Discover ATS boards via Bing Web Search API"
    )
    p_discover.add_argument("--out", dest="out_csv", required=True)
    p_discover.add_argument("--api-key", dest="api_key", required=True)
    p_discover.add_argument("--limit", dest="limit", type=int, default=50)

    args = parser.parse_args()

    if args.cmd == "enrich":
        enrich_registry(args.in_csv, args.out_csv)
        print(f"Wrote enriched registry to: {args.out_csv}")

    if args.cmd == "discover_bing":
        client = BingWebSearchClient(api_key=args.api_key)

        # Balanced multi-industry; remote-weighted; target regions implicitly via keywords
        queries = [
            "site:boards.greenhouse.io (engineer OR developer) remote",
            "site:jobs.lever.co (frontend OR fullstack) remote",
            "site:jobs.ashbyhq.com (frontend OR full-stack) remote",
            "site:apply.workable.com (frontend OR full stack) remote",
        ]

        rows = discover_ats_hosts(client, queries, limit_per_query=args.limit)
        write_csv(args.out_csv, rows)
        print(f"Wrote discovered rows to: {args.out_csv}")
