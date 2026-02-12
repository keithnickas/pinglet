import asyncio
import random
import time as time_module
from typing import List

from app.db import (
    get_urls_missing_description,
    insert_jobs,
    load_jobs,
    update_job_description,
)
from app.registry.loader import load_registry, Company
from app.registry.dispatcher import collect_for_company, is_crawlable
from app.collectors.details import fetch_description_from_url


def select_companies(companies: List[Company], limit: int) -> List[Company]:
    if not companies:
        return []
    weights = [max(0.01, c.priority_weight) for c in companies]
    return random.choices(companies, weights=weights, k=min(limit, len(companies)))


async def run_collection_cycle(
    registry_csv: str = "data/company_registry.enriched.csv",
    limit_companies: int = 50,
) -> dict:
    companies = load_registry(registry_csv)
    crawlable = [c for c in companies if is_crawlable(c)]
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
                # Use one timestamp for the whole run (stable + debuggable)
                await asyncio.to_thread(insert_jobs, jobs, stats["created_at_unix"])

                missing = get_urls_missing_description(limit=100)
                for url in missing:
                    try:
                        desc = fetch_description_from_url(url)
                        if desc and len(desc) >= 200:
                            update_job_description(url, desc)
                    except Exception as e:
                        print(f"[details] failed {url}: {e}")

                async with lock:
                    stats["jobs_inserted"] += len(jobs)

        except Exception as e:
            async with lock:
                stats["companies_failed"] += 1
            print(
                f"[collect] failed for {company.name} ({company.ats_type}:{company.ats_slug}): {e}"
            )

    await asyncio.gather(*(collect_one(c) for c in selected))
    return stats
