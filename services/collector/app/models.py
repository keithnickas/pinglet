from __future__ import annotations
from pydantic import BaseModel, Field, field_validator
from typing import Any, Optional
from enum import StrEnum


class Source(StrEnum):
    greenhouse = "greenhouse"
    lever = "lever"
    workday = "workday"
    ashby = "ashby"
    abbott = "abbott"


class JobSummary(BaseModel):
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
    badge: Optional[str] = None


class ScoredJob(BaseModel):
    job: JobSummary
    score: float
    apply: bool
    rationale: str
    salary_note: str = "unknown"


class JobRow(BaseModel):
    id: int
    status: str
    is_saved: Optional[bool] = None
    has_applied: Optional[bool] = None
    badge: Optional[str] = None
    source: Source
    company: str
    title: str
    url: str
    location: str
    description: Optional[str] = None
    posted_at: Optional[str] = None
    normalized: Optional[dict[str, Any]] = None

    # Legacy AI score (deprecated)
    score: Optional[float] = None

    # Deterministic alignment signal
    alignment_score: Optional[int] = None
    alignment_version: Optional[str] = None
    alignment_result: Optional[dict[str, Any]] = None  # JSON payload (contains subscores + reasons)

    # Secondary / transitional (avoid writing long-term)
    recommended_apply: Optional[bool] = Field(default=None, alias="apply")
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

    @field_validator("alignment_score", mode="before")
    @classmethod
    def _coerce_alignment_score(cls, v):
        if v is None:
            return None
        if isinstance(v, str) and v.isdigit():
            return int(v)
        return v

    class Config:
        populate_by_name = True


class JobPatch(BaseModel):
    has_applied: Optional[bool] = None
    is_saved: Optional[bool] = None
