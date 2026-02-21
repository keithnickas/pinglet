from __future__ import annotations

import json
from typing import Any, Dict
from openai import AsyncOpenAI

from .main import OPENAI_MODEL, PROMPT_VERSION
from .config import Profile
from .models import JobSummary, ScoredJob


# Create the client once; re-used across calls.
# The SDK reads OPENAI_API_KEY automatically from env.
client = AsyncOpenAI()


# Strict JSON schema so the model MUST return these fields.
# Structured Outputs (strict) is supported via the Responses API. :contentReference[oaicite:2]{index=2}
JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "score": {"type": "number", "minimum": 0, "maximum": 1},
        "apply": {"type": "boolean"},
        "salary_note": {"type": "string"},
        "rationale": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 2,
            "maxItems": 5,
        },
        "key_gaps": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 0,
            "maxItems": 5,
        },
    },
    "required": ["score", "apply", "salary_note", "rationale", "key_gaps"],
}


async def score_with_openai(job: JobSummary, profile: Profile) -> ScoredJob:
    """
    AI scoring using OpenAI Responses + strict JSON schema.

    Notes:
    - This does NOT apply anywhere; it only scores and explains.
    - You can tune the prompt and thresholds without touching DB or UI.
    """
    # Keep the input bounded. Descriptions can be huge.
    # You can refine later (e.g., keep only first N chars or strip HTML).
    description = job.description[:12_000]

    system = (
        "You are Pinglet, a job-matching engine for a Senior Front-End Engineer.\n"
        "Return ONLY valid JSON matching the provided schema.\n"
        "Scoring rules:\n"
        f"- Salary floor is ${profile.salary_floor_usd} base.\n"
        "- If salary is missing: salary_note='unknown' and do not penalize heavily.\n"
        "- If salary is below floor, set apply=true ONLY when benefits/mission/scope strongly align.\n"
        "- Prefer US-remote roles; if not remote-friendly and user is remote-only, score should be low.\n"
        "- Focus on frontend stack: React, Next.js, Vue, TypeScript, UI architecture, performance, testing.\n"
        f"- 'apply' must be true only when score >= {profile.min_score_to_surface}.\n"
    )

    user = (
        f"Candidate profile:\n{profile.summary}\n\n"
        f"Job:\n"
        f"- Company: {job.company}\n"
        f"- Title: {job.title}\n"
        f"- Location: {job.location}\n"
        f"- URL: {job.url}\n"
        f"- Description:\n{description}\n"
    )

    resp = await client.responses.create(
        prompt={
            "id": "pmpt_69891e15f17481969afea612ff58a75f0dd2f7b16749ccfe",
            "version": PROMPT_VERSION,
        },
        model=OPENAI_MODEL,
        input=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        text={
            "format": {
                "type": "json_schema",
                "name": "pinglet_job_score",
                "schema": JSON_SCHEMA,
            }
        },
        # If you don’t want OpenAI to store responses for this project, uncomment:
        # store=False,
    )

    raw = (
        resp.output_text
    )  # SDK helper to get the text output. :contentReference[oaicite:3]{index=3}
    data = json.loads(raw)

    # Convert the model JSON to our internal ScoredJob model
    rationale = "; ".join(data["rationale"])
    salary_note = data["salary_note"]

    return ScoredJob(
        job=job,
        score=float(data["score"]),
        apply=bool(data["apply"]),
        rationale=rationale,
        salary_note=salary_note,
    )
