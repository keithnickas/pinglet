from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class Profile:
    """
    Matching profile and guardrails.
    Edit this as you refine your preferences.
    """
    summary: str
    salary_floor_usd: int = 160_000
    min_score_to_surface: float = 0.80
    remote_only: bool = True

DEFAULT_PROFILE = Profile(
    summary=(
        "Senior Front-End Engineer. Strong React/Vue/TypeScript, UI architecture, DX, "
        "performance, testing. Salary floor $160k unless mission/benefits/scope tightly aligned. "
        "US-remote only."
    )
)
