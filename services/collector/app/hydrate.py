from __future__ import annotations

import json
import time as time_module
import sqlite3
from typing import Any

from .db import _con, update_job_salary, _exec_with_retry, _commit_with_retry
from .domain.models_core import RawJob, CandidateProfile
from .normalize.normalize import normalize_job
from .score.engine import score_job


def hydrate_jobs(candidate_profile: CandidateProfile, limit: int = 500) -> int:
    updated = 0
    now_unix = int(time_module.time())

    # Read rows with a short-lived connection so we don't hold the DB open
    con = _con()
    rows = con.execute(
        """
        SELECT
            id, url, source, company, source_job_id, posted_at, location, raw_payload_json, normalized_job_json, salary_min, salary_max, salary_raw
        FROM jobs
        WHERE raw_payload_json IS NOT NULL
          AND TRIM(raw_payload_json) != ''
          AND (
                normalized_job_json IS NULL OR TRIM(normalized_job_json) = ''
             OR alignment_result_json IS NULL OR TRIM(alignment_result_json) = ''
          )
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    con.close()

    for r in rows:
        salary_data = None
        job_id = r["id"]
        url = r["url"]
        desc = r["description"] if "description" in r.keys() else None

        try:
            payload: Any = json.loads(r["raw_payload_json"])
            if not isinstance(payload, dict):
                payload = {"_raw": payload}

            # Build a candidate raw string for salary extraction. Prefer an explicit
            # description text when available; otherwise JSON-dump the payload so the
            # regex/parser can scan any embedded salary fields (e.g., JSON-LD/baseSalary,
            # or fields like 'compensation', 'salary', etc.). This helps with
            # Greenhouse/Lever list endpoints which include structured fields in payload.
            salary_raw_candidate = desc if desc else json.dumps(payload, ensure_ascii=False)

            if not r["salary_min"] or not r["salary_max"]:
                salary_data = update_job_salary(
                    url,
                    salary_min=r["salary_min"] or None,
                    salary_max=r["salary_max"] or None,
                    currency=(
                        r["salary_currency"] if "salary_currency" in r.keys() else None
                    ),
                    period=r["salary_period"] if "salary_period" in r.keys() else None,
                    source=r["salary_source"] if "salary_source" in r.keys() else None,
                    raw=salary_raw_candidate,
                )
                if salary_data:
                    payload["salary_min"] = salary_data["salary_min"]
                    payload["salary_max"] = salary_data["salary_max"]
                    payload["salary_raw"] = salary_data["salary_raw"]

            raw = RawJob(
                source=r["source"],
                company=r["company"],
                source_job_id=r["source_job_id"] or "",
                url=url,
                location_text=r["location"],
                posted_at=r["posted_at"],
                payload=payload,
                salary_min=salary_data["salary_min"] if salary_data else None,
                salary_max=salary_data["salary_max"] if salary_data else None,
                salary_raw=salary_data["salary_raw"] if salary_data else None,
            )

            normalized = normalize_job(raw)
            alignment = score_job(normalized, candidate_profile)

            # Perform the UPDATE using a fresh short-lived connection to avoid
            # holding a connection open while doing expensive normalization/score work.
            update_sql = """
                UPDATE jobs
                SET normalized_job_json = ?,
                    normalized_at = COALESCE(normalized_at, ?),
                    alignment_result_json = ?,
                    alignment_score = ?,
                    alignment_version = ?,
                    aligned_at = COALESCE(aligned_at, ?)
                WHERE id = ?
            """

            for attempt in range(5):
                con2 = _con()
                try:
                    _exec_with_retry(
                        con2,
                        update_sql,
                        (
                            normalized.model_dump_json(),
                            now_unix,
                            alignment.model_dump_json(),
                            int(alignment.score_total),
                            alignment.version,
                            now_unix,
                            job_id,
                        ),
                        job_key=f"id:{job_id}",
                    )
                    _commit_with_retry(con2, job_key=f"id:{job_id}")
                    con2.close()
                    break
                except sqlite3.OperationalError as e:
                    con2.close()
                    if "locked" in str(e).lower() and attempt < 4:
                        time_module.sleep(0.05 * (2 ** attempt))
                        continue
                    raise

            updated += 1

        except Exception as e:
            print(f"[hydrate] failed id={job_id} url={url}: {e}")

    return updated
