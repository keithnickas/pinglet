from __future__ import annotations

import sqlite3
from pathlib import Path
import time
import logging
import re
from threading import Lock
from typing import Iterable, Any, Optional
import json

from .utils.salary import parse_salary_from_text
from .models import JobSummary, ScoredJob, JobRow
from .domain.models_core import CandidateProfile, RawJob

DB_PATH = Path(__file__).resolve().parent.parent / "pinglet.db"

# Global lock used to serialize physical writes to SQLite
_write_lock = Lock()


def _con() -> sqlite3.Connection:
    # Set a timeout so operations wait for locks to clear instead of failing immediately.
    # Enable WAL journaling to improve concurrency between readers and writers.
    # Allow connections to be used from different threads (we create a new connection per call,
    # but some callers run in threads).
    con = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA busy_timeout = 30000;")
    except Exception:
        # If pragmas fail for any reason, continue with the default connection.
        pass
    return con


def _exec_with_retry(
    con: sqlite3.Connection,
    sql: str,
    params: tuple = (),
    attempts: int = 15,
    base_delay: float = 0.1,
    *,
    job_key: str | None = None,
):
    """Execute SQL on a connection with retries for transient 'database is locked' errors."""
    logger = logging.getLogger(__name__)
    # Serialize physical execute calls across threads to avoid SQLite lock contention.
    # The lock is held only for the duration of the execute call.
    global _write_lock
    try:
        _write_lock
    except NameError:
        _write_lock = Lock()
    for i in range(attempts):
        try:
            with _write_lock:
                cur = con.execute(sql, params)
            return cur
        except sqlite3.OperationalError as e:
            raw_msg = str(e)
            msg = raw_msg.lower()
            if "locked" in msg and i < attempts - 1:
                # record instrumentation that we had to retry for this job (if provided)
                try:
                    _retry_record(job_key, op="exec", message=raw_msg)
                except Exception:
                    pass
                delay = base_delay * (2**i)
                logger.warning(
                    "sqlite busy - retrying (%d/%d) after %.3fs: %s",
                    i + 1,
                    attempts,
                    delay,
                    (sql.splitlines()[0] if sql else "<sql>")[:200],
                )
                time.sleep(delay)
                continue
            raise


def _retry_record(
    job_key: str | None,
    op: str | None = None,
    message: str | None = None,
    context: dict | None = None,
) -> None:
    """Record a retry occurrence.

    Best-effort behavior:
    - Insert a row into `retry_events` with `job_id` (if available), timestamp, op and message.
    - Increment `jobs.retry_count` for the job if available.
    - If DB writes fail, fall back to in-memory counters so we don't raise during retry handling.
    """
    import traceback

    ts = int(time.time())
    stack = None
    try:
        # capture a short stack for context
        stack = "\n".join(traceback.format_stack(limit=10))
    except Exception:
        stack = None
    job_id = None
    if job_key and isinstance(job_key, str) and job_key.startswith("id:"):
        try:
            job_id = int(job_key.split("id:", 1)[1])
        except Exception:
            job_id = None

    # Best-effort insert into retry_events (do not call _exec_with_retry to avoid recursion)
    try:
        con = _con()
        try:
            # Use the module-level write lock to serialize the physical write.
            with _write_lock:
                con.execute(
                    "INSERT INTO retry_events (job_id, event_ts, op, message, context_json, stack) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        job_id,
                        ts,
                        op,
                        (message[:1000] if message else None),
                        (json.dumps(context, ensure_ascii=False) if context else None),
                        (stack[:4000] if stack else None),
                    ),
                )
                con.commit()
        finally:
            try:
                con.close()
            except Exception:
                pass
    except Exception:
        # Swallow any DB failure here; fall back to in-memory below.
        pass

    # Try to increment jobs.retry_count in a best-effort fashion (avoid recursion)
    if job_id is not None:
        try:
            con2 = _con()
            try:
                with _write_lock:
                    con2.execute(
                        "UPDATE jobs SET retry_count = COALESCE(retry_count,0)+1 WHERE id = ?",
                        (job_id,),
                    )
                    con2.commit()
                return
            finally:
                try:
                    con2.close()
                except Exception:
                    pass
        except Exception:
            pass

    # Fallback to in-memory counters (thread-safe)
    global _retry_lock_counts
    try:
        _retry_lock_counts
    except NameError:
        _retry_lock_counts = Lock()
        _retry_counts = {}

    with _retry_lock_counts:
        key = job_key if job_key is not None else "<global>"
        _retry_counts[key] = _retry_counts.get(key, 0) + 1


def get_retry_stats() -> dict:
    """Return a copy of retry counts keyed by job_key."""
    out = {}
    # Read persisted counters from DB first (if present)
    try:
        con = _con()
        try:
            rows = con.execute(
                "SELECT id, url, retry_count FROM jobs WHERE retry_count IS NOT NULL AND retry_count > 0 ORDER BY retry_count DESC LIMIT 100"
            ).fetchall()
            for r in rows:
                out[f"id:{r['id']}"] = int(r["retry_count"])
        finally:
            try:
                con.close()
            except Exception:
                pass
    except Exception:
        # ignore DB read failures and fall back to in-memory only
        pass

    # Merge in-memory counters
    try:
        _retry_lock_counts
    except NameError:
        return out
    with _retry_lock_counts:
        for k, v in _retry_counts.items():
            out[k] = out.get(k, 0) + v
    return out


def dump_retry_stats(logger: logging.Logger | None = None, top_n: int = 20) -> None:
    """Log the top retry counts for diagnostic purposes."""
    if logger is None:
        logger = logging.getLogger(__name__)
    stats = get_retry_stats()
    if not stats:
        logger.info("retry stats: none")
        return
    items = sorted(stats.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    logger.info("retry stats top %d: %s", top_n, items)


def _commit_with_retry(
    con: sqlite3.Connection,
    attempts: int = 15,
    base_delay: float = 0.1,
    *,
    job_key: str | None = None,
):
    """Commit with retries for transient 'database is locked' errors."""
    logger = logging.getLogger(__name__)
    for i in range(attempts):
        try:
            with _write_lock:
                con.commit()
            return
        except sqlite3.OperationalError as e:
            raw_msg = str(e)
            msg = raw_msg.lower()
            if "locked" in msg and i < attempts - 1:
                try:
                    _retry_record(job_key, op="commit", message=raw_msg)
                except Exception:
                    pass
                delay = base_delay * (2**i)
                logger.warning(
                    "sqlite commit busy - retrying (%d/%d) after %.3fs: %s",
                    i + 1,
                    attempts,
                    delay,
                    raw_msg[:200],
                )
                time.sleep(delay)
                continue
            raise


def init_db() -> None:
    con = _con()
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            url TEXT NOT NULL UNIQUE,
            source TEXT NOT NULL,
            company TEXT NOT NULL,
            title TEXT NOT NULL,
            location TEXT NOT NULL,
            posted_at TEXT,
            description TEXT,
            created_at INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'new',

            is_saved INTEGER NOT NULL DEFAULT 0,
            has_applied INTEGER NOT NULL DEFAULT 0,

            source_job_id TEXT,
            
            raw_payload_json TEXT,
            normalized_job_json TEXT,
            normalized_at INTEGER,
            aligned_at INTEGER,
            alignment_result_json TEXT,
            alignment_score INTEGER,
            alignment_version TEXT,
            
            salary_min INT,
            salary_max INT,
            salary_currency TEXT,
            salary_period TEXT,
            salary_source TEXT,
            salary_raw TEXT
        )
    """
    )

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS scores (
            url TEXT PRIMARY KEY,
            score REAL NOT NULL,
            apply INTEGER NOT NULL,
            rationale TEXT NOT NULL,
            salary_note TEXT NOT NULL,
            scored_at INTEGER NOT NULL,
            scoring_mode TEXT,
            model TEXT,
            prompt_version TEXT,
            FOREIGN KEY (url) REFERENCES jobs(url)
        )
    """
    )
    _commit_with_retry(con)
    # Create retry_events table for richer retry diagnostics
    try:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS retry_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER,
                event_ts INTEGER NOT NULL,
                op TEXT,
                message TEXT,
                context_json TEXT,
                stack TEXT
            )
            """
        )
        _commit_with_retry(con)
    except Exception:
        # best-effort: ignore if creation fails
        pass

    try:
        con.execute(
            "CREATE INDEX IF NOT EXISTS retry_events_event_ts_idx ON retry_events(event_ts)"
        )
        _commit_with_retry(con)
    except Exception:
        pass
    # Ensure lightweight retry_count column exists for diagnostics
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(jobs)").fetchall()]
        if "retry_count" not in cols:
            try:
                con.execute("ALTER TABLE jobs ADD COLUMN retry_count INTEGER DEFAULT 0")
                _commit_with_retry(con)
            except Exception:
                # If ALTER fails (e.g., older SQLite edge cases), ignore; column is optional
                pass
    except Exception:
        # If pragma fails for any reason, ignore and continue
        pass
    con.close()


def insert_raw_jobs(raw_jobs: Iterable[RawJob], created_at_unix: int) -> int:
    """
    Inserts raw jobs if new (dedupes by URL for now).
    Stores raw payload and stable provider ID to enable deterministic normalization + scoring later.
    Returns count inserted.
    """
    con = _con()
    inserted = 0

    for j in raw_jobs:
        cur = _exec_with_retry(
            con,
            """
            INSERT OR IGNORE INTO jobs
            (
                url, source, company, title, location, posted_at, description, created_at,
                source_job_id, raw_payload_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                j.url,
                j.source,
                j.company,
                # display fields (not canonical)
                j.payload.get("title") if isinstance(j.payload, dict) else "",
                j.location_text or "",
                j.posted_at,
                "",  # leave blank; canonical lives in raw_payload_json
                created_at_unix,
                j.source_job_id,
                json.dumps(j.payload, ensure_ascii=False),
            ),
        )
        inserted += cur.rowcount

    _commit_with_retry(con)
    con.close()
    return inserted


#  This is legacy code for the original non-deterministic scoring approach, but we keep it around to support backfilling normalized data for older jobs that were inserted without raw payload (since we added raw_payload_json later). Newer jobs should always be inserted with raw payload, so this hydration step should be a no-op for them.
def insert_jobs(jobs: Iterable[JobSummary], created_at_unix: int) -> int:
    """
    Inserts jobs if new (dedupes by URL primary key).
    Returns count inserted.
    """
    con = _con()
    inserted = 0
    for j in jobs:
        cur = _exec_with_retry(
            con,
            """
            INSERT OR IGNORE INTO jobs
            (url, source, company, title, location, posted_at, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                j.url,
                j.source,
                j.company,
                j.title,
                j.location,
                j.posted_at,
                j.description,
                created_at_unix,
            ),
        )
        inserted += cur.rowcount
        print(f"Inserted {j.url} ({j.title})")
        _commit_with_retry(con)
    con.close()
    return inserted


def get_unscored_urls(limit: int = 200) -> list[str]:
    con = _con()
    rows = con.execute(
        """
        SELECT j.url
        FROM jobs j
        LEFT JOIN scores s ON s.url = j.url
        WHERE s.url IS NULL
        ORDER BY j.created_at DESC
        LIMIT ?
    """,
        (limit,),
    ).fetchall()
    con.close()
    return [r["url"] for r in rows]


def load_jobs(urls: list[str]) -> list[JobSummary]:
    if not urls:
        return []
    con = _con()
    q = ",".join(["?"] * len(urls))
    rows = con.execute(
        f"""
        SELECT   url, source, company, title, location, posted_at, description, created_at, status,
        salary_min, salary_max, salary_currency, salary_period, salary_source, salary_raw
        FROM jobs
        WHERE url IN ({q})
    """,
        urls,
    ).fetchall()
    con.close()
    return [JobSummary(**dict(r)) for r in rows]


def save_score(
    scored: ScoredJob,
    scored_at_unix: int,
    scoring_mode: str,
    model: str,
    prompt_version: str,
) -> None:
    con = _con()
    try:
        _exec_with_retry(
            con,
            """
            INSERT INTO scores (url, score, apply, rationale, salary_note, scored_at, scoring_mode, model, prompt_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                score=excluded.score,
                apply=excluded.apply,
                rationale=excluded.rationale,
                salary_note=excluded.salary_note,
                scored_at=excluded.scored_at,
                scoring_mode=excluded.scoring_mode,
                model=excluded.model,
                prompt_version=excluded.prompt_version
        """,
            (
                scored.job.url,
                float(scored.score),
                1 if scored.apply else 0,
                scored.rationale,
                scored.salary_note,
                scored_at_unix,
                scoring_mode,
                model,
                prompt_version,
            ),
        )
        _commit_with_retry(con)
    finally:
        con.close()


APPLY_THRESHOLD = 70


def list_jobs(
    ids: list[int] | None = None,
    min_score: float | None = None,
    status: str | None = None,
    recommended: bool | None = None,
    saved: bool | None = None,
    applied: bool | None = None,
    limit: int = 50,
    company: str | None = None,
) -> list[JobRow]:
    con = _con()

    where: list[str] = []
    params: list[object] = []

    if ids:
        q = ",".join(["?"] * len(ids))
        where.append(f"j.id IN ({q})")
        params.extend(ids)

    if status:
        where.append("j.status = ?")
        params.append(status)

    # Treat min_score as deterministic alignment score (compat)
    if min_score is not None:
        where.append("(j.alignment_score IS NOT NULL AND j.alignment_score >= ?)")
        params.append(int(min_score))

    # Deterministic recommendation derived from alignment score
    if recommended is not None:
        if recommended:
            where.append("(j.alignment_score IS NOT NULL AND j.alignment_score >= ?)")
            params.append(APPLY_THRESHOLD)
        else:
            where.append("(j.alignment_score IS NULL OR j.alignment_score < ?)")
            params.append(APPLY_THRESHOLD)

    if saved is not None:
        where.append("j.is_saved = ?")
        params.append(1 if saved else 0)

    if applied is not None:
        where.append("j.has_applied = ?")
        params.append(1 if applied else 0)

    if company is not None:
        where.append("j.company = ?")
        params.append(company)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    rows = con.execute(
        f"""
        SELECT
            j.id,
            j.status, j.is_saved, j.has_applied,
            j.source, j.company, j.title, j.url, j.location, j.posted_at,
            j.description, j.normalized_job_json as normalized,
            j.salary_min, j.salary_max, j.salary_currency, j.salary_period,

            -- Deterministic alignment signal
            j.alignment_score,
            j.alignment_version,
            j.alignment_result_json,

            -- Legacy AI scoring (still available)
            s.score, s.apply AS recommended_apply, s.salary_note, s.rationale,
            s.scoring_mode, s.model, s.prompt_version
        FROM jobs j
        LEFT JOIN scores s ON s.url = j.url
        {where_sql}
        ORDER BY
            CASE WHEN j.alignment_score IS NULL THEN 1 ELSE 0 END,
            j.alignment_score DESC,
            j.created_at DESC
        LIMIT ?
        """,
        (*params, limit),
    ).fetchall()

    con.close()

    out: list[JobRow] = []
    for r in rows:
        d: dict[str, Any] = dict(r)

        raw = d.pop("alignment_result_json", None)
        raw = d.pop("normalized", None)  # legacy normalized payload (if any)
        if raw:
            try:
                d["alignment_result"] = json.loads(raw)
                d["normalized"] = json.loads(raw)
            except Exception:
                d["alignment_result"] = None
                d["normalized"] = None
        else:
            d["alignment_result"] = None
            d["normalized"] = None

        # Optional: enforce deterministic recommended_apply regardless of legacy
        if d.get("alignment_score") is not None:
            d["recommended_apply"] = bool(int(d["alignment_score"]) >= APPLY_THRESHOLD)
        else:
            d["recommended_apply"] = None

        out.append(JobRow(**d))

    return out


def set_status(url: str, status: str) -> None:
    con = _con()
    try:
        _exec_with_retry(con, "UPDATE jobs SET status=? WHERE url=?", (status, url))
        _commit_with_retry(con)
    finally:
        con.close()


def update_job_salary(
    url: str,
    salary_min,
    salary_max,
    currency,
    period: str = "annual",
    source: str = "unknown",
    raw: str = None,
) -> None:
    con = _con()
    try:
        # If caller did not provide concrete salary fields, try to parse from raw text.
        parsed = None
        try:
            parsed = parse_salary_from_text(raw) if raw else None
        except Exception:
            parsed = None

        # Decide final values: prefer explicit args if provided, otherwise use parsed values.
        final_min = salary_min if salary_min is not None else (
            int(parsed.min) if parsed and parsed.min is not None else None
        )
        final_max = salary_max if salary_max is not None else (
            int(parsed.max) if parsed and parsed.max is not None else None
        )

        final_currency = currency if currency is not None else (
            parsed.currency if parsed and parsed.currency is not None else None
        )

        # normalize period values (support parser values 'year'/'hour' and callers passing 'annual')
        if period:
            p = period.lower()
            if p in ("annual", "year", "yearly", "annually"):
                final_period = "year"
            elif p in ("hour", "hourly", "per_hour", "per hour"):
                final_period = "hour"
            else:
                final_period = p
        else:
            final_period = parsed.period if parsed and parsed.period is not None else None

        final_source = source or (parsed.source if parsed else None)
        final_raw = raw if raw is not None else (parsed.raw if parsed else None)

        _exec_with_retry(
            con,
            """
            UPDATE jobs
            SET salary_min=?, salary_max=?, salary_currency=?, salary_period=?, salary_source=?, salary_raw=?
            WHERE url=?
            """,
            (final_min, final_max, final_currency, final_period, final_source, final_raw, url),
        )
        _commit_with_retry(con)

        # Return the canonicalized salary data so callers (hydrate, backfill) can use it immediately.
        return {
            "salary_min": final_min,
            "salary_max": final_max,
            "salary_currency": final_currency,
            "salary_period": final_period,
            "salary_source": final_source,
            "salary_raw": final_raw,
        }
    finally:
        con.close()


def update_job_description(url: str, description: str) -> int:
    con = _con()
    try:
        cur = _exec_with_retry(
            con,
            """
            UPDATE jobs
            SET description = ?
            WHERE url = ?
            """,
            (description, url),
        )
        _commit_with_retry(con)
        n = cur.rowcount
        return n
    finally:
        con.close()


def get_urls_missing_description(limit: int = 200) -> list[str]:
    con = _con()
    rows = con.execute(
        """
        SELECT url
        FROM jobs
        WHERE description IS NULL
           OR length(trim(description)) < 200
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    con.close()
    return [r["url"] for r in rows]


def _derive_status(has_applied: bool, is_saved: bool) -> str:
    if has_applied:
        return "applied"
    if is_saved:
        return "saved"
    return "new"


def get_job_flags(job_id: int) -> tuple[bool, bool]:
    con = _con()
    row = con.execute(
        "SELECT has_applied, is_saved FROM jobs WHERE id=?",
        (job_id,),
    ).fetchone()
    con.close()
    if row is None:
        raise KeyError(f"job id not found: {job_id}")
    return (bool(row["has_applied"]), bool(row["is_saved"]))


def patch_job_flags(
    job_id: int, has_applied: bool | None, is_saved: bool | None
) -> dict:
    curr_has_applied, curr_is_saved = get_job_flags(job_id)

    next_has_applied = curr_has_applied if has_applied is None else has_applied
    next_is_saved = curr_is_saved if is_saved is None else is_saved
    next_status = _derive_status(next_has_applied, next_is_saved)

    con = _con()
    try:
        _exec_with_retry(
            con,
            """
            UPDATE jobs
            SET has_applied=?, is_saved=?, status=?
            WHERE id=?
            """,
            (
                1 if next_has_applied else 0,
                1 if next_is_saved else 0,
                next_status,
                job_id,
            ),
        )
        _commit_with_retry(con)
    finally:
        con.close()

    return {
        "id": job_id,
        "has_applied": next_has_applied,
        "is_saved": next_is_saved,
        "status": next_status,
    }


def purge_retry_events(
    keep_days: int | None = None, max_rows: int | None = None
) -> dict:
    """Purge old retry events.

    - If `keep_days` is provided, delete events older than now - keep_days.
    - If `max_rows` is provided, keep only the newest `max_rows` events.

    Returns a dict with keys: deleted_by_age, deleted_by_rows, remaining.
    """
    logger = logging.getLogger(__name__)
    out = {"deleted_by_age": 0, "deleted_by_rows": 0, "remaining": 0}
    now = int(time.time())
    con = _con()
    try:
        if keep_days is not None:
            cutoff = now - int(keep_days) * 86400
            cur = _exec_with_retry(
                con, "DELETE FROM retry_events WHERE event_ts < ?", (cutoff,)
            )
            _commit_with_retry(con)
            out["deleted_by_age"] = cur.rowcount if cur is not None else 0

        if max_rows is not None:
            total = con.execute("SELECT count(1) as c FROM retry_events").fetchone()[0]
            if total > int(max_rows):
                to_delete = total - int(max_rows)
                _exec_with_retry(
                    con,
                    "DELETE FROM retry_events WHERE id IN (SELECT id FROM retry_events ORDER BY event_ts ASC LIMIT ?)",
                    (to_delete,),
                )
                _commit_with_retry(con)
                out["deleted_by_rows"] = to_delete

        out["remaining"] = con.execute(
            "SELECT count(1) as c FROM retry_events"
        ).fetchone()[0]
    except Exception as e:
        logger.exception("purge_retry_events failed: %s", e)
    finally:
        try:
            con.close()
        except Exception:
            pass

    return out
