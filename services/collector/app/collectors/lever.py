from __future__ import annotations
import requests
from typing import List
from ..models import Job

def fetch(company_slug: str, company_name: str) -> List[Job]:
    """
    Lever public postings endpoint:
    https://api.lever.co/v0/postings/{company}?mode=json
    """
    url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()

    out: List[Job] = []
    for j in data:
        out.append(Job(
            source="lever",
            company=company_name,
            title=j.get("text") or "",
            url=j.get("hostedUrl") or "",
            location=j.get("categories", {}).get("location", "Unknown"),
            posted_at=str(j.get("createdAt")) if j.get("createdAt") else None,
            description=j.get("descriptionPlain") or j.get("description") or "",
        ))
    return out
