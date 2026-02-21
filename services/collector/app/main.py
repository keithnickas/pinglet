from __future__ import annotations
from contextlib import asynccontextmanager
from typing import Optional
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import asyncio

from fastapi.params import Query
from .api.export_job import export_job as export_jobs_impl

PROMPT_VERSION = "2"
OPENAI_MODEL = "gpt-4o-mini"

from dotenv import load_dotenv

### Load the .env file FIRST, before other imports
load_dotenv()

import os
import time as time_module
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .registry.company_registry_tool import enrich_registry
from .jobs.collect_jobs import run_collection_cycle
from .models import JobPatch

from .config import DEFAULT_PROFILE
from .db import (
    init_db,
    load_jobs,
    save_score,
    list_jobs,
    set_status,
    patch_job_flags,
)
from .scoring import score_locally
from .scoring_openai import score_with_openai


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(run_collection_cycle, "interval", minutes=30)
    scheduler.add_job(
        enrich_registry,
        "interval",
        args=("data/company_registry.csv", "data/company_registry.enriched.csv"),
        hours=24,
    )
    scheduler.start()

    try:
        # yield control to the app runtime; keep scheduler running
        yield
    finally:
        # cleanly stop the scheduler on shutdown
        try:
            scheduler.shutdown(wait=False)
        except Exception:
            pass


app = FastAPI(title="Pinglet Collector", version="0.1.0", lifespan=lifespan)


# Allow your Next app to call this API locally
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/collect/run")
async def collect_now(company_name: Optional[str] = Query(default=None)):
    result = await run_collection_cycle(company_name=company_name)
    return result or {"ok": True}


@app.get("/jobs")
def jobs(
    minScore: Optional[float] = None,
    status: Optional[str] = None,
    recommended: Optional[bool] = Query(default=None),
    saved: Optional[bool] = Query(default=None),
    applied: Optional[bool] = Query(default=None),
    company: Optional[str] = None,
    limit: int = 50,
):
    return list_jobs(
        min_score=minScore,
        status=status,
        recommended=recommended,
        saved=saved,
        applied=applied,
        company=company.capitalize() if company else None,
        limit=limit,
    )

@app.get("/jobs/export")
def export_jobs(
    ids: list[int] | None = Query(default=None, description="Job IDs to export"),
    minScore: float | None = None,
    status: str | None = None,
    recommended: bool | None = Query(default=None),
    saved: bool | None = Query(default=None),
    applied: bool | None = Query(default=None),
    limit: int = 5000,
):

    return export_jobs_impl(
        ids=ids,
        minScore=minScore,
        status=status,
        recommended=recommended,
        saved=saved,
        applied=applied,
        limit=limit,
    )

@app.patch("/jobs/status")
def update_status(url: str, status: str):
    # status examples: new | applied | ignored | saved
    set_status(url, status)
    return {"ok": True, "url": url, "status": status}

@app.patch("/jobs/{id}")
def update_job(id: int, patch: JobPatch):
    print(f"Received patch for job {id}: has_applied={patch.has_applied}, is_saved={patch.is_saved}")
    state = patch_job_flags(id, patch.has_applied, patch.is_saved)
    return {"ok": True, **state}


@app.post("/scores/rescore")
async def rescore(limit: int = 50):
    now = int(time_module.time())
    #urls = get_unscored_urls(limit=0)  # ignore; we want recent jobs instead
    # simplest: just rescore newest N jobs (including already scored)
    from .db import _con

    con = _con()
    rows = con.execute(
        """
        SELECT url FROM jobs
        ORDER BY created_at DESC
        LIMIT ?
    """,
        (limit,),
    ).fetchall()
    con.close()

    target_urls = [r["url"] for r in rows]
    jobs_to_score = load_jobs(target_urls)

    use_ai = bool(os.getenv("OPENAI_API_KEY"))

    rescored = 0

    if use_ai:
        coros = [score_with_openai(job, DEFAULT_PROFILE) for job in jobs_to_score]
        scored_jobs = await asyncio.gather(*coros)
    else:
        scored_jobs = [score_locally(job, DEFAULT_PROFILE) for job in jobs_to_score]

    for sj in scored_jobs:
        save_score(
            sj,
            scored_at_unix=now,
            scoring_mode="openai" if use_ai else "heuristic",
            model=OPENAI_MODEL if use_ai else "n/a",
            prompt_version=PROMPT_VERSION,
        )
        rescored += 1

    return {
        "ok": True,
        "rescored": rescored,
        "mode": "openai" if use_ai else "heuristic",
        "prompt_version": PROMPT_VERSION,
    }
