from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional, Literal


Seniority = Literal["intern", "junior", "mid", "senior", "staff", "lead", "principal", "manager", "unknown"]
RoleFamily = Literal[
    "frontend", "backend", "fullstack", "mobile", "platform", "data",
    "devops", "security", "product", "design", "unknown"
]
LocationType = Literal["remote", "hybrid", "onsite", "unknown"]

class RawJob(BaseModel):
    source: str
    company: str
    source_job_id: str
    url: str
    location_text: Optional[str] = None
    # fallback for Abbott feed
    location: Optional[str] = None
    cityState: Optional[str] = None
    city: Optional[str] = None  
    postedDate: Optional[str] = None
    
    posted_at: Optional[str] = None
    payload: dict  # full raw provider payload
    badge: Optional[str] = None

class NormalizedJob(BaseModel):
    source: str
    company: str
    source_job_id: str
    url: str
    title: str
    badge: Optional[str] = None

    location_text: Optional[str] = None
    location_type: LocationType = "unknown"
    posted_at: Optional[str] = None

    seniority: Seniority = "unknown"
    role_family: RoleFamily = "unknown"

    core_stack: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)

    notes: list[str] = Field(default_factory=list)

class CandidateProfile(BaseModel):
    target_role_families: list[RoleFamily] = Field(default_factory=list)
    target_seniority: list[Seniority] = Field(default_factory=list)

    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    preferred_stack: list[str] = Field(default_factory=list)

    avoid_keywords: list[str] = Field(default_factory=list)
    location_preferences: list[LocationType] = Field(default_factory=list)

class ScoreReason(BaseModel):
    label: str
    delta: int
    evidence: list[str] = Field(default_factory=list)

class AlignmentResult(BaseModel):
    score_total: int  # 0..100
    subscores: dict[str, int]
    reasons: list[ScoreReason]
    version: str = "v1"  # deterministic rubric version
