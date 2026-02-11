from __future__ import annotations
from pydantic import BaseModel
from typing import Optional, Literal

Source = Literal["greenhouse", "lever", "workday", "ashby", "abbott"]  # we’ll add ashby next

class Job(BaseModel):
    """
    Normalized job object stored in SQLite and returned to the UI.
    """
    source: Source
    company: str
    title: str
    url: str
    location: str
    posted_at: Optional[str] = None
    description: str

class ScoredJob(BaseModel):
    job: Job
    score: float
    apply: bool
    rationale: str
    salary_note: str = "unknown"

class JobRow(BaseModel):
    source: Source
    company: str
    title: str
    url: str
    location: str
    posted_at: Optional[str] = None
    score: Optional[float] = None
    apply: Optional[bool] = None
    salary_note: Optional[str] = None
    rationale: Optional[str] = None
    scoring_mode: Optional[str] = None
    model: Optional[str] = None
    prompt_version: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None
