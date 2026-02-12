# collectors/details.py
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Optional, Tuple
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup


UA = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0 Safari/537.36"
    )
}


def _clean_text(s: str) -> str:
    s = re.sub(r"\r", "", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    # remove junk
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text("\n")
    return _clean_text(text)


def _get(url: str, timeout: int = 20) -> requests.Response:
    r = requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    return r


def _post(url: str, payload: dict, timeout: int = 20) -> requests.Response:
    r = requests.post(url, json=payload, headers=UA, timeout=timeout)
    r.raise_for_status()
    return r


def _is_greenhouse(url: str) -> bool:
    h = urlparse(url).netloc.lower()
    return "boards.greenhouse.io" in h or "greenhouse.io" in h


def _is_lever(url: str) -> bool:
    h = urlparse(url).netloc.lower()
    return "jobs.lever.co" in h or "lever.co" in h


def _is_ashby(url: str) -> bool:
    h = urlparse(url).netloc.lower()
    return "ashbyhq.com" in h


def _parse_greenhouse(url: str) -> Optional[Tuple[str, str]]:
    """
    boards.greenhouse.io/{board}/jobs/{jobId}
    returns (board, jobId)
    """
    p = urlparse(url)
    parts = [x for x in p.path.split("/") if x]
    # e.g. ["arizeai", "jobs", "5739165004"]
    if len(parts) >= 3 and parts[1] == "jobs":
        board = parts[0]
        job_id = parts[2]
        if job_id.isdigit():
            return board, job_id
    return None


def _parse_lever(url: str) -> Optional[Tuple[str, str]]:
    """
    jobs.lever.co/{company}/{postingId}
    returns (company, postingId)
    """
    p = urlparse(url)
    parts = [x for x in p.path.split("/") if x]
    if len(parts) >= 2:
        company = parts[0]
        posting_id = parts[1]
        # Lever posting id is usually UUID-like
        if len(posting_id) >= 8:
            return company, posting_id
    return None


def _parse_ashby(url: str) -> Optional[Tuple[Optional[str], Optional[str]]]:
    """
    Try to find orgSlug + jobId from URL patterns.
    Ashby has multiple formats. We try:
    - query params: jobId, organizationSlug
    - path includes /job/{jobId} or /posting/{jobId} etc.
    """
    p = urlparse(url)
    qs = parse_qs(p.query)
    job_id = (qs.get("jobId") or qs.get("job_id") or [None])[0]
    org = (qs.get("organizationSlug") or qs.get("org") or [None])[0]

    if job_id:
        return org, job_id

    # attempt to pick job id from path
    # common-ish: /jobs/<id> or /job/<id> or /posting/<id>
    m = re.search(r"/(job|jobs|posting|postings)/([a-f0-9\-]{8,})", p.path, re.I)
    if m:
        return org, m.group(2)

    # some pages: /<org>/jobs/<id>
    parts = [x for x in p.path.split("/") if x]
    if len(parts) >= 3 and parts[1] in ("jobs", "job", "posting", "postings"):
        maybe_org = parts[0]
        maybe_id = parts[2]
        return maybe_org, maybe_id

    return None


def fetch_description_from_url(url: str) -> str:
    """
    Returns *plain text* description.
    Raises on hard failures.
    """
    if _is_greenhouse(url):
        parsed = _parse_greenhouse(url)
        if parsed:
            board, job_id = parsed
            api = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}?content=true"
            data = _get(api).json()
            # GH returns 'content' HTML; sometimes also 'description' etc.
            html = data.get("content") or ""
            if html.strip():
                return _html_to_text(html)

        # fallback: scrape page
        html = _get(url).text
        return _html_to_text(html)

    if _is_lever(url):
        parsed = _parse_lever(url)
        if parsed:
            company, posting_id = parsed
            api = f"https://api.lever.co/v0/postings/{company}/{posting_id}?mode=json"
            data = _get(api).json()
            # Lever JSON has "description" (html) and sometimes "lists"
            html = data.get("description") or ""
            if html.strip():
                return _html_to_text(html)
            # If description missing, try assembling from lists
            lists = data.get("lists") or []
            if lists:
                chunks = []
                for section in lists:
                    title = section.get("text") or ""
                    content = section.get("content") or []
                    body = "\n".join(
                        _html_to_text(x) for x in content if isinstance(x, str)
                    )
                    chunks.append(_clean_text(f"{title}\n{body}".strip()))
                merged = "\n\n".join([c for c in chunks if c])
                if merged.strip():
                    return merged

        # fallback: scrape page
        html = _get(url).text
        return _html_to_text(html)

    if _is_ashby(url):
        org, job_id = _parse_ashby(url) or (None, None)
        if job_id and org:
            api = f"https://api.ashbyhq.com/posting-api/job?jobId={job_id}&organizationSlug={org}"
            data = _get(api).json()
            # Ashby often has a structured description or HTML fields
            html = (
                data.get("jobPosting", {}).get("descriptionHtml")
                or data.get("jobPosting", {}).get("description")
                or ""
            )
            if isinstance(html, str) and html.strip():
                return _html_to_text(html)

        # fallback: scrape page and try to extract the main posting content
        html = _get(url).text
        # sometimes description sits in JSON inside a script tag; simplest is text extraction:
        return _html_to_text(html)

    # default fallback: scrape
    html = _get(url).text
    return _html_to_text(html)
