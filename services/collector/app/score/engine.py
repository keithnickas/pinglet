from __future__ import annotations
from typing import Iterable

from ..domain.models_core import (
    CandidateProfile,
    NormalizedJob,
    AlignmentResult,
    ScoreReason,
)

ALIGNMENT_VERSION = "v1"
DEFAULT_APPLY_THRESHOLD = 70


def score_job(job: NormalizedJob, cand: CandidateProfile) -> AlignmentResult:
    """
    Deterministic alignment scoring (0..100) with explainable deltas.
    No AI in scoring.
    """

    reasons: list[ScoreReason] = []
    subs: dict[str, int] = {}

    job_tokens = _token_set(job.core_stack + job.keywords + [job.title])
    must = _token_set(cand.must_have_skills)
    nice = _token_set(cand.nice_to_have_skills)
    pref = _token_set(cand.preferred_stack)
    avoid = _token_set(cand.avoid_keywords)

    # 1) Role family fit (25)
    rf = 0
    if cand.target_role_families:
        if job.role_family in cand.target_role_families:
            rf = 25
            reasons.append(ScoreReason(label="Role family match", delta=+25, evidence=[job.role_family]))
        else:
            rf = 5
            reasons.append(ScoreReason(label="Role family mismatch", delta=-20, evidence=[job.role_family]))
    else:
        rf = 12
        reasons.append(ScoreReason(label="Role family not specified", delta=+12, evidence=[]))
    subs["role_family_fit"] = rf

    # 2) Seniority fit (20)
    sen = 0
    if cand.target_seniority:
        if job.seniority in cand.target_seniority:
            sen = 20
            reasons.append(ScoreReason(label="Seniority match", delta=+20, evidence=[job.seniority]))
        else:
            sen = 6
            reasons.append(ScoreReason(label="Seniority mismatch", delta=-14, evidence=[job.seniority]))
    else:
        sen = 10
        reasons.append(ScoreReason(label="Seniority not specified", delta=+10, evidence=[]))
    subs["seniority_fit"] = sen

    # 3) Must-have overlap (25)
    must_score = _overlap_score(job_tokens, must, weight=25)
    subs["must_have_overlap"] = must_score
    if must:
        hits = sorted(job_tokens & must)
        if hits:
            reasons.append(ScoreReason(label="Must-have skills overlap", delta=+must_score, evidence=hits))
        else:
            reasons.append(ScoreReason(label="No must-have overlap", delta=-(25 - must_score), evidence=[]))
    else:
        # No must-haves specified — don't punish; give a neutral partial.
        reasons.append(ScoreReason(label="No must-have skills specified", delta=+10, evidence=[]))
        subs["must_have_overlap"] = max(subs["must_have_overlap"], 10)

    # 4) Preferred stack fit (20)
    pref_score = _overlap_score(job_tokens, pref, weight=20)
    subs["stack_fit"] = pref_score
    if pref:
        hits = sorted(job_tokens & pref)
        if hits:
            reasons.append(ScoreReason(label="Preferred stack overlap", delta=+pref_score, evidence=hits))
        else:
            reasons.append(ScoreReason(label="Preferred stack missing", delta=-(20 - pref_score), evidence=[]))
    else:
        reasons.append(ScoreReason(label="Preferred stack not specified", delta=+8, evidence=[]))
        subs["stack_fit"] = max(subs["stack_fit"], 8)

    # 5) Location fit (10)
    loc = 0
    if cand.location_preferences:
        if job.location_type in cand.location_preferences:
            loc = 10
            reasons.append(ScoreReason(label="Location preference match", delta=+10, evidence=[job.location_type]))
        else:
            loc = 2
            reasons.append(ScoreReason(label="Location preference mismatch", delta=-8, evidence=[job.location_type]))
    else:
        loc = 5
        reasons.append(ScoreReason(label="Location preference not specified", delta=+5, evidence=[]))
    subs["location_fit"] = loc

    # Penalty: avoid keywords (up to -15)
    penalty = 0
    avoid_hits = sorted(job_tokens & avoid)
    if avoid_hits:
        penalty = min(15, 5 * len(avoid_hits))
        reasons.append(ScoreReason(label="Avoid keywords present", delta=-penalty, evidence=avoid_hits))

    total = sum(subs.values()) - penalty
    total = max(0, min(100, int(total)))

    # Sort reasons by absolute impact (biggest first)
    reasons_sorted = sorted(reasons, key=lambda r: abs(r.delta), reverse=True)

    return AlignmentResult(
        score_total=total,
        subscores=subs,
        reasons=reasons_sorted,
        version=ALIGNMENT_VERSION,
    )


def recommended_apply(alignment_score: int, threshold: int = DEFAULT_APPLY_THRESHOLD) -> bool:
    return alignment_score >= threshold


def _token_set(items: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for x in items:
        if not x:
            continue
        s = str(x).lower().strip()
        if not s:
            continue
        # split basic punctuation/whitespace
        for part in _split_tokens(s):
            if part:
                out.add(part)
    return out


def _split_tokens(s: str) -> list[str]:
    # minimal tokenizer; improve later
    for ch in [",", ".", ":", ";", "(", ")", "/", "\\", "|", "-", "_", "\n", "\t"]:
        s = s.replace(ch, " ")
    return [p for p in s.split(" ") if p]


def _overlap_score(job_tokens: set[str], target: set[str], weight: int) -> int:
    if not target:
        return 0
    hit = len(job_tokens & target)
    total = max(1, len(target))
    return int(round(weight * (hit / total)))
