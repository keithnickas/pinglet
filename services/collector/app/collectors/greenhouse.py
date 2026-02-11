from __future__ import annotations
import requests
from typing import List
from ..models import Job

def fetch(board_token: str, company_name: str) -> List[Job]:
    """
    Greenhouse public jobs endpoint:
    https://boards-api.greenhouse.io/v1/boards/{token}/jobs
    """
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()

    out: List[Job] = []
    for j in data.get("jobs", []):
        out.append(Job(
            source="greenhouse",
            company=company_name,
            title=j.get("title") or "",
            url=j.get("absolute_url") or "",
            location=(j.get("location") or {}).get("name", "Unknown"),
            posted_at=j.get("updated_at"),
            description=j.get("content") or "",
        ))
    return out
