from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable
from .models import Job, ScoredJob, JobRow

DB_PATH = Path(__file__).resolve().parent.parent / "jobs.db"


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    con = _con()
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            url TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            company TEXT NOT NULL,
            title TEXT NOT NULL,
            location TEXT NOT NULL,
            posted_at TEXT,
            description TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'new'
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
        salary_min, salary_max, salary_currency, salary_period, salary_raw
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
    min_score: float | None = None, status: str | None = None, limit: int = 50
) -> list[JobRow]:
    """
    Return jobs joined with scores (if any).
    """
    con = _con()

    where = []
    params = []

    if status:
        where.append("j.status = ?")
        params.append(status)

    if min_score is not None:
        where.append("(s.score IS NOT NULL AND s.score >= ?)")
        params.append(min_score)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    rows = con.execute(
        f"""
        SELECT
            j.source, j.company, j.title, j.url, j.location, j.posted_at,
            s.score, s.apply, s.salary_note, s.rationale,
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
