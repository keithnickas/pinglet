from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable
from .models import Job, ScoredJob, JobRow

DB_PATH = Path(__file__).resolve().parent.parent / "pinglet.db"


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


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
            description TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'new',

            is_saved INTEGER NOT NULL DEFAULT 0,
            has_applied INTEGER NOT NULL DEFAULT 0,

            salary_min REAL,
            salary_max REAL,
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
    con.commit()
    con.close()


def insert_jobs(jobs: Iterable[Job], created_at_unix: int) -> int:
    """
    Inserts jobs if new (dedupes by URL primary key).
    Returns count inserted.
    """
    con = _con()
    inserted = 0
    for j in jobs:
        cur = con.execute(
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
    con.commit()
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


def load_jobs(urls: list[str]) -> list[Job]:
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
    return [Job(**dict(r)) for r in rows]


def save_score(
    scored: ScoredJob,
    scored_at_unix: int,
    scoring_mode: str,
    model: str,
    prompt_version: str,
) -> None:
    con = _con()
    con.execute(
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
    con.commit()
    con.close()


def list_jobs(
    ids: list[int] | None = None,
    min_score: float | None = None,
    status: str | None = None,
    recommended: bool | None = None,
    saved: bool | None = None,
    applied: bool | None = None,
    limit: int = 50,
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

    if min_score is not None:
        where.append("(s.score IS NOT NULL AND s.score >= ?)")
        params.append(min_score)

    # AI recommendation
    if recommended is not None:
        where.append("COALESCE(s.apply, 0) = ?")
        params.append(1 if recommended else 0)

    # User saved
    if saved is not None:
        where.append("j.is_saved = ?")
        params.append(1 if saved else 0)

    # User applied
    if applied is not None:
        where.append("j.has_applied = ?")
        params.append(1 if applied else 0)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    rows = con.execute(
        f"""
        SELECT
            j.id,
            j.status, j.is_saved, j.has_applied,
            j.source, j.company, j.title, j.url, j.location, j.posted_at,
            j.description,
            j.salary_min, j.salary_max, j.salary_currency, j.salary_period,
            s.score, s.apply AS recommended_apply, s.salary_note, s.rationale,
            s.scoring_mode, s.model, s.prompt_version
        FROM jobs j
        LEFT JOIN scores s ON s.url = j.url
        {where_sql}
        ORDER BY COALESCE(s.scored_at, j.created_at) DESC
        LIMIT ?
        """,
        (*params, limit),
    ).fetchall()

    con.close()
    return [JobRow(**dict(r)) for r in rows]


def set_status(url: str, status: str) -> None:
    con = _con()
    con.execute("UPDATE jobs SET status=? WHERE url=?", (status, url))
    con.commit()
    con.close()


def update_job_salary(
    url: str, salary_min, salary_max, currency, period, source, raw
) -> None:
    con = _con()
    con.execute(
        """
        UPDATE jobs
        SET salary_min=?, salary_max=?, salary_currency=?, salary_period=?, salary_source=?, salary_raw=?
        WHERE url=?
        """,
        (salary_min, salary_max, currency, period, source, raw, url),
    )
    con.commit()
    con.close()


def update_job_description(url: str, description: str) -> int:
    con = _con()
    cur = con.execute(
        """
        UPDATE jobs
        SET description = ?
        WHERE url = ?
        """,
        (description, url),
    )
    con.commit()
    n = cur.rowcount
    con.close()
    return n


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
    con.execute(
        """
        UPDATE jobs
        SET has_applied=?, is_saved=?, status=?
        WHERE id=?
        """,
        (1 if next_has_applied else 0, 1 if next_is_saved else 0, next_status, job_id),
    )
    con.commit()
    con.close()

    return {
        "id": job_id,
        "has_applied": next_has_applied,
        "is_saved": next_is_saved,
        "status": next_status,
    }
