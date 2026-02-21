import json
from datetime import datetime
from fastapi import Response, Query, HTTPException

from app.db import list_jobs

def export_job(
    ids: list[int] | None = Query(default=None, description="Job IDs to export"),
    minScore: float | None = None,
    status: str | None = None,
    recommended: bool | None = Query(default=None),
    saved: bool | None = Query(default=None),
    applied: bool | None = Query(default=None),
    limit: int = 5000,
):
    rows = list_jobs(
        min_score=minScore,
        status=status,
        recommended=recommended,
        saved=saved,
        applied=applied,
        limit=limit,
        ids=ids,  # add this to list_jobs (see below)
    )

    if ids and len(rows) != len(set(ids)):
        # optional: warn if some ids not found
        found = {r.id for r in rows}
        missing = [i for i in ids if i not in found]
        if missing:
            raise HTTPException(status_code=404, detail={"missing_ids": missing})

    lines: list[str] = []
    for r in rows:
        recommended_apply = getattr(r, "recommended_apply", None)
        if recommended_apply is None and hasattr(r, "apply"):
            recommended_apply = r.apply

        doc = {
            "id": r.id,  # <-- primary identifier for export
            "url": r.url,
            "source": r.source,
            "company": r.company,
            "title": r.title,
            "location": r.location,
            "posted_at": r.posted_at,
            "status": r.status,
            "is_saved": bool(r.is_saved) if r.is_saved is not None else False,
            "has_applied": bool(r.has_applied) if r.has_applied is not None else False,
            "score": r.score,
            "recommended_apply": recommended_apply,
            "salary": {
                "min": r.salary_min,
                "max": r.salary_max,
                "currency": r.salary_currency,
                "period": r.salary_period,
            },
            "text": (
                f"{r.company} — {r.title} ({r.location})\n"
                f"ID: {r.id} | Source: {r.source} | Status: {r.status}\n"
                f"Saved: {bool(r.is_saved)} | Applied: {bool(r.has_applied)} | "
                f"Recommended: {bool(recommended_apply) if recommended_apply is not None else 'unknown'} | "
                f"Score: {r.score if r.score is not None else 'unknown'}\n"
                f"URL: {r.url}\n\n"
                f"{r.description or ''}"
            ),
        }
        lines.append(json.dumps(doc, ensure_ascii=False))

    payload = "\n".join(lines) + "\n"
    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    filename = f"pinglet-jobs-{r.company.replace(' ', '-').replace('/', '-')}-{ts}.jsonl"

    return Response(
        content=payload,
        media_type="application/jsonl",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
