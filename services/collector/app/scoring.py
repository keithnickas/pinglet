from __future__ import annotations
from .models import JobSummary, ScoredJob
from .config import Profile

def _has(text: str, *keywords: str) -> bool:
    t = text.lower()
    return any(k.lower() in t for k in keywords)

def score_locally(job: JobSummary, profile: Profile) -> ScoredJob:
    """
    Transparent, simple scoring (no AI yet).
    You’ll understand and tweak it easily.

    Later we can add an OpenAI scoring mode that outputs JSON.
    """
    text = f"{job.title}\n{job.location}\n{job.description}".lower()
    score = 0.0
    why = []

    # Stack match
    if _has(text, "typescript", "ts"):
        score += 0.18; why.append("TypeScript")
    if _has(text, "react", "next.js", "nextjs"):
        score += 0.18; why.append("React/Next")
    if _has(text, "vue"):
        score += 0.18; why.append("Vue")

    # Senior scope
    if _has(text, "architecture", "frontend architecture", "ui architecture"):
        score += 0.14; why.append("Architecture scope")
    if _has(text, "lead", "mentor", "ownership", "stakeholder"):
        score += 0.10; why.append("Leadership/ownership")

    # Quality
    if _has(text, "jest", "cypress", "playwright", "testing"):
        score += 0.08; why.append("Testing")
    if _has(text, "performance", "accessibility", "a11y"):
        score += 0.06; why.append("Perf/A11y")

    # Remote filter
    # - If location contains "remote", treat it as remote-friendly
    # - Otherwise look in full text
    remote_signal = ("remote" in job.location.lower()) or _has(text, "remote", "distributed", "work from home")

    if profile.remote_only:
        if remote_signal:
            score += 0.10; why.append("Remote-friendly")
    else:
        score -= 0.25; why.append("No clear remote signal")


    score = max(0.0, min(1.0, score))
    apply = score >= profile.min_score_to_surface
    rationale = ", ".join(why) if why else "Baseline match signals only"

    return ScoredJob(job=job, score=score, apply=apply, rationale=rationale, salary_note="unknown")
