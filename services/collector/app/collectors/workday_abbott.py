from __future__ import annotations

import re
import time
import requests
from typing import List, Optional
from urllib.parse import urlencode

from bs4 import BeautifulSoup
from ..models import Job


def fetch(start_url: str, company_name: str, keywords: str, limit: int = 200) -> List[Job]:
    """
    Abbott branded careers site fetch.
    - Fetch search results HTML
    - Extract job URLs / titles where possible
    - Optionally enrich by fetching job detail pages (later)
    """
    # Build URL like: https://www.jobs.abbott/us/en/search-results?keywords=front%20end
    url = f"{start_url}?{urlencode({'keywords': keywords})}"

    r = requests.get(url, timeout=30, headers={
        "User-Agent": "Pinglet/0.1 (+local dev)",
        "Accept-Language": "en-US,en;q=0.9",
    })
    r.raise_for_status()

    soup = BeautifulSoup(r.text, "html.parser")

    out: List[Job] = []
    seen = set()

    # Abbott pages typically include job links containing "/job/<id>/"
    for a in soup.select("a[href]"):
        href = a.get("href") or ""
        if "/job/" not in href:
            continue

        # Make absolute
        if href.startswith("/"):
            job_url = "https://www.jobs.abbott" + href
        elif href.startswith("http"):
            job_url = href
        else:
            continue

        if job_url in seen:
            continue
        seen.add(job_url)

        title = (a.get_text(strip=True) or "").strip()
        if not title:
            # If anchor text is empty, we can leave title blank for now
            title = "Unknown"

        out.append(Job(
            source="web",
            company=company_name,
            title=title,
            url=job_url,
            location="Unknown",
            posted_at=None,
            description="",
        ))

        if len(out) >= limit:
            break

    return out
