from __future__ import annotations
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from enum import StrEnum

class Source(StrEnum):
    greenhouse = "greenhouse"
    lever = "lever"
    workday = "workday"
    ashby = "ashby"
    abbott = "abbott"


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
    id: int
    status: str

    is_saved: Optional[bool] = None
    has_applied: Optional[bool] = None

    source: Source
    company: str
    title: str
    url: str
    location: str
    description: Optional[str] = None
    posted_at: Optional[str] = None

    score: Optional[float] = None

    # AI recommendation (not user action)
    recommended_apply: Optional[bool] = Field(default=None, alias="apply")

    salary_note: Optional[str] = None
    rationale: Optional[str] = None
    scoring_mode: Optional[str] = None
    model: Optional[str] = None
    prompt_version: Optional[str] = None

    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None
    
    @field_validator("is_saved", "has_applied", "recommended_apply", mode="before")
    @classmethod
    def _coerce_int_bool(cls, v):
        if v is None:
            return None
        if isinstance(v, bool):
            return v
        if isinstance(v, int):
            return bool(v)
        return v

    class Config:
        populate_by_name = True


class JobPatch(BaseModel):
    has_applied: Optional[bool] = None
    is_saved: Optional[bool] = None
