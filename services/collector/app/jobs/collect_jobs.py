import asyncio
import random
import time as time_module
import json
from typing import List, Optional

from app.db import (
    get_urls_missing_description,
    insert_raw_jobs,
    update_job_description,
    update_job_salary,
    get_retry_stats,
)
from app.registry.loader import load_registry, Company
from app.registry.dispatcher import collect_for_company, is_crawlable
from app.collectors.details import fetch_description_from_url
from app.hydrate import hydrate_jobs


def select_companies(companies: List[Company], limit: int) -> List[Company]:
    if not companies:
        return []
    weights = [max(0.01, c.priority_weight) for c in companies]
    k = min(limit, len(companies))
    return random.choices(companies, weights=weights, k=k)


async def run_collection_cycle(
    registry_csv: str = "data/company_registry.enriched.csv",
    limit_companies: int = 50,
    company_name: Optional[str] = None,
) -> dict:
    from ..domain.profile_loader import load_candidate_profile

    candidate_profile = load_candidate_profile()

    companies = load_registry(registry_csv)
    crawlable = [c for c in companies if is_crawlable(c)]

    if company_name:
        name_l = company_name.strip().lower()
        filtered = [c for c in crawlable if c.name.strip().lower() == name_l]
        selected = filtered  # run exactly this company (no sampling)
    else:
        selected = select_companies(crawlable, limit_companies)

    lock = asyncio.Lock()
    stats = {
        "companies_selected": len(selected),
        "companies_succeeded": 0,
        "companies_failed": 0,
        "jobs_collected": 0,
        "jobs_inserted": 0,
        "created_at_unix": int(time_module.time()),
    }

    async def collect_one(company):
        try:
            jobs = await asyncio.to_thread(collect_for_company, company)

            async with lock:
                stats["companies_succeeded"] += 1
                stats["jobs_collected"] += len(jobs)

            if jobs:
                # Insert returns count actually inserted (INSERT OR IGNORE)
                inserted = await asyncio.to_thread(
                    insert_raw_jobs, jobs, stats["created_at_unix"]
                )
                async with lock:
                    stats["jobs_inserted"] += inserted

        except Exception as e:
            async with lock:
                stats["companies_failed"] += 1
            print(
                f"[collect] failed for {company.name} ({company.ats_type}:{company.ats_slug}): {e}"
            )

    # 1) Collect + insert sequentially to avoid concurrent DB writers
    for c in selected:
        await collect_one(c)

    # 2) Hydrate ONCE after ingestion (normalize + align)
    await asyncio.to_thread(hydrate_jobs, candidate_profile)

    # 3) Optional legacy description backfill for jobs missing descriptions - this is a temporary measure until we have more robust collection of descriptions in the initial collection step
    missing = get_urls_missing_description(limit=100)
    for url in missing:
        try:
            desc = fetch_description_from_url(url)
            if desc and len(desc) >= 200:
                update_job_description(url, desc)
                update_job_salary(url, salary_min=None, salary_max=None, currency=None, raw=desc)
        except Exception as e:
            print(f"[details] failed {url}: {e}")

    try:
        retry_stats = get_retry_stats()
        items = sorted(retry_stats.items(), key=lambda kv: kv[1], reverse=True)[:10]
        stats["retry_top"] = items
    except Exception:
        stats["retry_top"] = []

    # persist full retry stats for diagnostics
    try:
        fname = f"/tmp/pinglet_retry_stats_{stats['created_at_unix']}.json"
        with open(fname, "w") as fh:
            json.dump(retry_stats, fh)
        stats["retry_file"] = fname
    except Exception:
        stats["retry_file"] = None

    return stats
