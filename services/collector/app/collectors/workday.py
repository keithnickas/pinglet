from __future__ import annotations

import requests
from typing import List, Optional

from ..models import Job


def fetch(
    tenant: str,
    sites: list[str],
    company_name: str,
    search_text: str = "",
    limit: int = 100,
    locale: str = "en-US",
    shards: Optional[list[str]] = None,
    fetch_details: bool = False,
) -> List[Job]:
    """
    Workday CXS fetch with automatic fallback across:
    - site slugs
    - locale-prefixed paths (en-US/<site>)
    - shard variants (wd5, wd3, etc.)
    """
    shards = shards or ["wd5"]
    last_err: Optional[Exception] = None

    # Workday sometimes expects locale in the CXS "site" segment.
    def site_variants(site: str) -> list[str]:
        return [site, f"{locale}/{site}"]

    for shard in shards:
        base = f"https://{tenant}.{shard}.myworkdayjobs.com"

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Accept-Language": f"{locale},{locale.split('-')[0].lower()};q=0.9",
            "User-Agent": "Pinglet/0.1 (+local dev)",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": base,
        }

        for site in sites:
            for site_path in site_variants(site):
                try:
                    return _fetch_for_site(
                        base=base,
                        tenant=tenant,
                        site_path=site_path,
                        public_site=site,  # used for building human-facing job URLs
                        company_name=company_name,
                        search_text=search_text,
                        limit=limit,
                        headers=headers,
                        fetch_details=fetch_details,
                    )
                except Exception as e:
                    last_err = e
                    continue

    raise last_err or RuntimeError("Workday fetch failed for unknown reasons")


def _fetch_for_site(
    base: str,
    tenant: str,
    site_path: str,
    public_site: str,
    company_name: str,
    search_text: str,
    limit: int,
    headers: dict,
    fetch_details: bool,
) -> List[Job]:

    url = f"{base}/wday/cxs/{tenant}/{site_path}/jobs"

    out: List[Job] = []
    offset = 0
    page_size = min(50, limit)

    while len(out) < limit:
        payload_variants = [
            # Variant A: simplest (often works best)
            {"limit": page_size, "offset": offset, "searchText": (search_text or "")},
            # Variant B: include appliedFacets only if non-empty
            {
                "appliedFacets": {},
                "limit": page_size,
                "offset": offset,
                "searchText": (search_text or ""),
            },
            # Variant C: include sort (some tenants want a sort field)
            {
                "limit": page_size,
                "offset": offset,
                "searchText": (search_text or ""),
                "sortBy": "date",
            },
        ]

        # r = requests.post(url, json=payload_variants, timeout=30, headers=headers)

        last_payload_err = None
        data = None

        for payload in payload_variants:
            r = requests.post(url, json=payload, timeout=30, headers=headers)

            if r.status_code == 200:
                data = r.json()
                break

            # If we get a 500, try the next payload variant.
            # If we get 400/403 etc, still try next variant (some tenants are picky).
            last_payload_err = RuntimeError(
                f"Workday jobs endpoint failed {r.status_code} url={url} payload={payload} body={r.text[:300]}"
            )

        if data is None:
            # All variants failed
            raise last_payload_err

        if r.status_code != 200:
            raise RuntimeError(
                f"Workday jobs endpoint failed {r.status_code} url={url} body={r.text[:500]}"
            )

        data = r.json()
        postings = data.get("jobPostings") or []
        if not postings:
            break

        for p in postings:
            title = p.get("title") or ""
            posted_at = p.get("postedOn") or None
            location = p.get("locationsText") or p.get("location") or "Unknown"

            external_path = p.get("externalPath")
            job_url = ""

            # Build public job URL (human-facing)
            if isinstance(external_path, str) and external_path.startswith("/"):
                job_url = f"{base}/{public_site}{external_path}"
            else:
                external_url = p.get("externalUrl")
                if isinstance(external_url, str) and external_url.startswith("http"):
                    job_url = external_url

            if not job_url:
                continue

            description = ""
            if (
                fetch_details
                and isinstance(external_path, str)
                and external_path.startswith("/")
            ):
                detail_url = f"{base}/wday/cxs/{tenant}/{site_path}{external_path}"
                try:
                    d = requests.get(detail_url, timeout=30, headers=headers)
                    if d.status_code == 200:
                        detail = d.json()
                        info = detail.get("jobPostingInfo") or {}
                        description = (
                            info.get("jobDescription")
                            or info.get("jobDescriptionHtml")
                            or ""
                        )
                except Exception:
                    description = ""

            out.append(
                Job(
                    source="workday",
                    company=company_name,
                    title=title,
                    url=job_url,
                    location=location,
                    posted_at=posted_at,
                    description=description,
                )
            )

            if len(out) >= limit:
                break

        offset += page_size

    return out
