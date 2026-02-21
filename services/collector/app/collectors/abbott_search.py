from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import requests

from ..domain.models_core import RawJob

from ..models import JobSummary # Use JobSummary for normalized output
from .abbott_detail import fetch_abbott_job_details
from urllib.parse import urlparse, urlunparse, urlencode, parse_qsl


def _extract_json_value_after_key(html: str, key: str) -> str | None:
    """
    Extracts the JSON *value* immediately after `"key":` in an HTML/JS blob.
    Returns the raw JSON string for that value (object/array/string/null/etc.).
    """
    # Find `"key"` or `key` occurrences. Your snippet shows `eagerLoadRefineSearch":{...`
    i = html.find(key)
    if i == -1:
        return None

    # Find the first ':' after the key (handles ... "key": ...)
    colon = html.find(":", i)
    if colon == -1:
        return None

    # Skip whitespace
    j = colon + 1
    while j < len(html) and html[j] in " \t\r\n":
        j += 1

    if j >= len(html):
        return None

    # If it's null/true/false/number, parse via json.JSONDecoder().raw_decode
    # If it's object/array/string, same approach works.
    decoder = json.JSONDecoder()
    try:
        _, end = decoder.raw_decode(html[j:])
        return html[j : j + end]
    except Exception:
        return None


def _with_query(url: str, **params) -> str:
    parts = urlparse(url)
    q = dict(parse_qsl(parts.query))
    q.update({k: v for k, v in params.items() if v is not None})
    return urlunparse(parts._replace(query=urlencode(q, doseq=True)))


def fetch(
    company_name: str, careers_url: str, keywords: str, limit: int = 200
) -> List[RawJob]:
    """
    Abbott (Phenom) search-results page embeds eagerLoadRefineSearch with jobs[].
    We extract it and map into RawJob objects.

    NOTE: This does not rely on Workday CXS endpoints.
    """
    search_url = _with_query(careers_url, keywords=keywords)
    print(f"[abbott_search] fetching {careers_url} for {company_name}")
    r = requests.get(
        search_url,
        timeout=30,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    r.raise_for_status()
    html = r.text
    key = "eagerLoadRefineSearch"

    # show the first 200 chars after the first match
    i = html.find(key)

    # show the first 200 chars after the last match
    j = html.rfind(key)

    blob = _extract_json_value_after_key(html, "eagerLoadRefineSearch")
    if not blob or blob.strip() == "null":
        return []

    try:
        eager = json.loads(blob)
    except Exception:
        return []

    eager = json.loads(blob)
    jobs = ((eager.get("data") or {}).get("jobs")) or []

    out: List[RawJob] = []

    for j in jobs[:limit]:
        title = j.get("title") or ""
        location = j.get("location") or j.get("cityStateCountry") or "Unknown"
        posted_at = j.get("postedDate") or None

        job_id = str(j.get("jobId") or j.get("reqId") or "").strip()
        if not job_id:
            continue

        # Public job page (consistent with your /us/en/job/<id>/ examples)
        job_seq = str(j.get("jobSeqNo") or "")
        baseUrl = "https://www.jobs.abbott"
        public_url = f"{baseUrl}/us/en/job/{job_id}"
        if job_seq:
            public_url += f"?seq={job_seq}"  # helps avoid accidental URL collisions

        # Parse Details Page for APPLY_URL and description teaser and skills
        fetch_abbott_job_details(public_url)

        apply_url = j.get("applyUrl") or ""

        teaser = (
            (j.get("ml_job_parser") or {}).get("descriptionTeaser")
            or j.get("descriptionTeaser")
            or ""
        )
        skills = j.get("ml_skills") or []
        skills_line = ", ".join(skills[:40]) if isinstance(skills, list) else ""

        desc_parts = []
        if apply_url:
            desc_parts.append(f"APPLY_URL: {apply_url}")
        if skills_line:
            desc_parts.append(f"SKILLS: {skills_line}")
        if teaser:
            desc_parts.append(teaser)

        out.append(
            RawJob(
                source_job_id=job_id,
                source="abbott",
                company=company_name,
                title=title,
                url=public_url,
                location=location,
                posted_at=posted_at,
                description="\n\n".join(desc_parts).strip(),
                badge=j.get("badge") or None,
                payload=j,
            )
        )

    return out
