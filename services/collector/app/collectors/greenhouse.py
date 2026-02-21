from __future__ import annotations
import requests
from typing import List
from ..domain.models_core import RawJob

def fetch(board_token: str, company_name: str) -> List[RawJob]:
    """
    Greenhouse public jobs endpoint:
    https://boards-api.greenhouse.io/v1/boards/{token}/jobs
    """
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()

    out: List[RawJob] = []
    for j in data.get("jobs", []):
        job_id = j.get("id")
        abs_url = j.get("absolute_url") or ""

        out.append(
            RawJob(
                source="greenhouse",
                company=company_name,
                source_job_id=str(job_id) if job_id is not None else "",  # keep string
                url=abs_url,
                location_text=(j.get("location") or {}).get("name"),
                posted_at=j.get("updated_at"),
                payload=j,  # store the raw dict from the list endpoint
            )
        )
    return out
