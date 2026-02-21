from __future__ import annotations
from datetime import datetime, timezone

from ..collectors.abbott_detail import fetch_abbott_job_details

from ..domain.models_core import (
    RawJob,
    NormalizedJob,
    LocationType,
    RoleFamily,
    Seniority,
)


# --- tiny deterministic lexicons (expand later) ---

STACK_TOKENS = {
    "react": ["react", "reactjs", "react.js"],
    "typescript": ["typescript", "ts"],
    "javascript": ["javascript", "js"],
    "node": ["node", "nodejs", "node.js"],
    "python": ["python"],
    "java": ["java"],
    "aws": ["aws", "amazon web services"],
    "gcp": ["gcp", "google cloud"],
    "azure": ["azure"],
    "kubernetes": ["kubernetes", "k8s"],
    "docker": ["docker"],
    "graphql": ["graphql"],
    "postgres": ["postgres", "postgresql"],
}

ROLE_FAMILY_RULES: list[tuple[RoleFamily, list[str]]] = [
    ("frontend", ["front end", "frontend", "ui", "web"]),
    ("backend", ["back end", "backend", "api"]),
    ("fullstack", ["full stack", "fullstack"]),
    ("mobile", ["ios", "android", "mobile"]),
    ("platform", ["platform", "infrastructure", "infra"]),
    (
        "data",
        ["data engineer", "data engineering", "analytics", "ml", "machine learning"],
    ),
    ("devops", ["devops", "sre", "site reliability"]),
    ("security", ["security", "appsec"]),
    ("product", ["product manager", "product management"]),
    ("design", ["designer", "design engineer", "ux"]),
]


SENIORITY_RULES: list[tuple[Seniority, list[str]]] = [
    ("intern", ["intern"]),
    ("junior", ["junior", "jr", "entry level", "entry-level", "associate", "new grad"]),
    ("mid", ["mid", "ii", "intermediate", "level 2", "l2"]),
    ("senior", ["senior", "sr", "iii", "level 3", "l3"]),
    ("staff", ["staff", "principal"]),
    ("lead", ["lead", "manager", "head of"]),
]


def normalize_job(raw: RawJob) -> NormalizedJob:
    if raw.source == "greenhouse":
        return normalize_greenhouse(raw)
    if raw.source == "lever":
        return normalize_lever(raw)
    if raw.source == "abbott":
        return normalize_abbott(raw)
    if raw.source == "ashby":
        # Ashby normalization can be added later; for now just return a basic normalized job with minimal parsing.
        return NormalizedJob(
            source=raw.source,
            company=raw.company,
            source_job_id=raw.source_job_id,
            url=raw.url,
            title=(raw.payload or {}).get("title", "").strip() or "(untitled)",
            location_text=raw.location_text,
            location_type=infer_location_type(raw.location_text),
            posted_at=raw.posted_at,
            seniority="unknown",
            role_family="unknown",
            core_stack=[],
            keywords=[],
            responsibilities=[],
            requirements=[],
            notes=["basic normalization for Ashby; full parsing can be added later"],
        )
    raise ValueError(f"Unsupported source: {raw.source}")


# --- provider normalizers ---


def normalize_greenhouse(raw: RawJob) -> NormalizedJob:
    p = raw.payload or {}
    title = (p.get("title") or "").strip()

    loc_text = raw.location_text or (
        (p.get("location") or {}).get("name")
        if isinstance(p.get("location"), dict)
        else None
    )
    location_type = infer_location_type(loc_text)

    # Greenhouse list endpoint commonly provides updated_at (ISO-ish). Keep as-is.
    posted_at = raw.posted_at

    text_blob = " ".join(
        [
            title,
            loc_text or "",
            # list endpoint does NOT contain full content reliably; keep minimal
        ]
    ).lower()

    core_stack = extract_stack(text_blob)
    role_family = infer_role_family(title.lower())
    seniority = infer_seniority(title.lower())

    notes: list[str] = []
    # Explicitly note that full description is not present unless you fetched job detail.
    notes.append("greenhouse:list endpoint; full description not fetched")

    return NormalizedJob(
        source=raw.source,
        company=raw.company,
        source_job_id=raw.source_job_id,
        url=raw.url,
        title=title or "(untitled)",
        location_text=loc_text,
        location_type=location_type,
        posted_at=posted_at,
        seniority=seniority,
        role_family=role_family,
        core_stack=core_stack,
        keywords=[],
        responsibilities=[],
        requirements=[],
        notes=notes,
    )


def normalize_lever(raw: RawJob) -> NormalizedJob:
    p = raw.payload or {}
    title = (p.get("text") or "").strip() or (p.get("title") or "").strip()

    loc_text = raw.location_text or (
        (p.get("categories") or {}).get("location")
        if isinstance(p.get("categories"), dict)
        else None
    )
    location_type = infer_location_type(loc_text)

    posted_at = normalize_lever_created_at(raw.posted_at)

    # Lever payload often has descriptionPlain/description; use it for tokenization
    desc = p.get("descriptionPlain") or p.get("description") or ""
    text_blob = " ".join([title, loc_text or "", desc]).lower()

    core_stack = extract_stack(text_blob)
    role_family = infer_role_family(title.lower())
    seniority = infer_seniority(title.lower())

    # Optional: basic requirement/responsibility extraction can come later.
    notes: list[str] = []
    if not desc:
        notes.append("lever:description missing in payload")

    return NormalizedJob(
        source=raw.source,
        company=raw.company,
        source_job_id=raw.source_job_id,
        url=raw.url,
        title=title or "(untitled)",
        location_text=loc_text,
        location_type=location_type,
        posted_at=posted_at,
        seniority=seniority,
        role_family=role_family,
        core_stack=core_stack,
        keywords=[],
        responsibilities=[],
        requirements=[],
        notes=notes,
    )

def normalize_abbott(raw: RawJob) -> NormalizedJob:
    # Placeholder for future Abbott-specific normalization logic.
    # For now, we can treat it similarly to Lever or Greenhouse, depending on the payload structure.
    p = raw.payload or {}
    d = fetch_abbott_job_details(raw.url)
    # `fetch_abbott_job_details` returns a tuple: (title, location, description, salary)
    title = ""
    loc_text = None
    posted_at = raw.posted_at
    desc = ""
    if isinstance(d, dict):
        title = (d.get("title") or "").strip()
        loc_text = (d.get("location") or "").strip() or None
        posted_at = (d.get("postedDate") or posted_at)
        desc = (d.get("description") or "").strip()
    elif isinstance(d, (list, tuple)) and len(d) >= 3:
        _t, _loc, _desc = d[0], d[1], d[2]
        title = (_t or "").strip()
        loc_text = (_loc or "").strip() or None
        desc = (_desc or "").strip()
        print(f"Fetched Abbott job details for {raw.url}: title='{title}', location='{loc_text}', description length={len(desc)}")
    else:
        # fallback to payload/raw if fetch failed
        title = (p.get("title") or p.get("text") or "").strip()
        loc_text = raw.location_text or (
            (p.get("cityState") or {}).get("city")
            if isinstance(p.get("cityState"), dict)
            else None
        )
    location_type = infer_location_type(loc_text)

    text_blob = " ".join([title, loc_text or "", desc or ""]).lower()

    core_stack = extract_stack(text_blob)
    role_family = infer_role_family(title.lower())
    seniority = infer_seniority(title.lower())

    notes: list[str] = []
    if not desc:
        notes.append("abbott:description missing in payload")

    return NormalizedJob(
        source=raw.source,
        company=raw.company,
        source_job_id=raw.source_job_id,
        url=raw.url,
        title=title or "(untitled)",
        location_text=loc_text,
        location_type=location_type,
        posted_at=posted_at,
        seniority=seniority,
        role_family=role_family,
        core_stack=core_stack,
        keywords=[],
        responsibilities=[],
        requirements=[],
        notes=notes,
    )

# --- helpers (deterministic) ---


def normalize_lever_created_at(posted_at: str | None) -> str | None:
    """
    Lever createdAt is usually epoch milliseconds as a string.
    Convert to ISO 8601 UTC.
    """
    if not posted_at:
        return None
    s = str(posted_at).strip()
    if s.isdigit():
        # epoch ms
        ms = int(s)
        dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
        return dt.isoformat()
    # if it's already ISO-ish, keep it
    return posted_at


def infer_location_type(location_text: str | None) -> LocationType:
    if not location_text:
        return "unknown"
    t = location_text.lower()
    if "remote" in t:
        return "remote"
    if "hybrid" in t:
        return "hybrid"
    # crude: if it names a city/state, treat as onsite
    return "onsite"


def infer_role_family(title_lower: str) -> RoleFamily:
    for rf, needles in ROLE_FAMILY_RULES:
        if any(n in title_lower for n in needles):
            return rf  # type: ignore[return-value]
    return "unknown"


def infer_seniority(title_lower: str) -> Seniority:
    for sen, needles in SENIORITY_RULES:
        if any(n in title_lower for n in needles):
            return sen  # type: ignore[return-value]
    return "unknown"


def extract_stack(text_lower: str) -> list[str]:
    hits: list[str] = []
    for canonical, variants in STACK_TOKENS.items():
        if any(v in text_lower for v in variants):
            hits.append(canonical)
    return sorted(set(hits))
