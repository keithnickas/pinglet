from __future__ import annotations
import requests
from typing import List
from ..domain.models_core import RawJob

def fetch(company_slug: str, company_name: str) -> List[RawJob]:
    """
    Lever public postings endpoint:
    https://api.lever.co/v0/postings/{company}?mode=json
    """
    url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()

    out: List[RawJob] = []
    for j in data:
        # Lever stable id usually exists as "id"
        job_id = j.get("id") or ""
        hosted_url = j.get("hostedUrl") or ""

        out.append(
            RawJob(
                source="lever",
                company=company_name,
                source_job_id=str(job_id),
                url=hosted_url,
                location_text=(j.get("categories") or {}).get("location"),
                # keep as string for now; you can convert ms->ISO in the normalizer
                posted_at=str(j.get("createdAt")) if j.get("createdAt") else None,
                payload=j,  # store full raw posting
            )
        )
    return out
