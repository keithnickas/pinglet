# app/collectors/ashby.py
from __future__ import annotations
import requests
from typing import List
from ..domain.models_core import RawJob


def fetch(board_token: str, company_name: str) -> List[RawJob]:
    """
    Ashby public job postings API (published postings).
    Uses the company job board slug from https://jobs.ashbyhq.com/<slug>
    """
    # NOTE: Ashby documents public job postings access via their API docs. :contentReference[oaicite:3]{index=3}
    url = f"https://api.ashbyhq.com/posting-api/job-board/{board_token}?includeCompensation=true"  # if this differs in your testing, we’ll swap to the observed endpoint
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()

    out: List[RawJob] = []
    for j in data.get("jobPostings", []) or data.get("jobs", []) or []:
        out.append(
            RawJob(
                source="ashby",
                company=company_name,
                source_job_id=str(j.get("id") or j.get("jobId") or j.get("postingId") or ""),
                url=j.get("jobUrl") or j.get("applyUrl") or "",
                location_text=(j.get("locationName") or j.get("location") or "Unknown"),
                posted_at=j.get("publishedAt") or j.get("updatedAt"),
                payload=j,
                badge=j.get("badge") or None,
            )
        )
    return out
