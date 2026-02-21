from __future__ import annotations

import threading
import time
import sqlite3

from app import db


def ensure_job() -> int:
    con = db._con()
    try:
        row = con.execute("SELECT id FROM jobs LIMIT 1").fetchone()
        if row:
            return int(row["id"])
        # insert a minimal job
        con.execute(
            "INSERT INTO jobs (url, source, company, title, location, created_at) VALUES (?, ?, ?, ?, ?, strftime('%s','now'))",
            ("https://example.local/job-test", "synthetic", "testco", "Test Job", "Remote"),
        )
        con.commit()
        row = con.execute("SELECT id FROM jobs WHERE url = ?", ("https://example.local/job-test",)).fetchone()
        return int(row["id"])
    finally:
        con.close()


def hold_exclusive(duration: float):
    con = db._con()
    try:
        # begin an exclusive transaction so other writers will get 'database is locked'
        con.execute("BEGIN EXCLUSIVE")
        print(f"[lock] holding exclusive lock for {duration}s")
        time.sleep(duration)
        con.commit()
        print("[lock] released exclusive lock")
    finally:
        con.close()


def attempt_update(job_id: int):
    # create a connection that fails fast on locks (timeout=0) so we trigger retries
    con = sqlite3.connect(db.DB_PATH, timeout=0, check_same_thread=False)
    con.row_factory = sqlite3.Row
    try:
        sql = "UPDATE jobs SET title = title || 'x' WHERE id = ?"
        print("[update] attempting update that should hit retries")
        cur = db._exec_with_retry(con, sql, (job_id,), job_key=f"id:{job_id}")
        db._commit_with_retry(con, job_key=f"id:{job_id}")
        print(f"[update] update completed, rowcount={cur.rowcount}")
    finally:
        try:
            con.close()
        except Exception:
            pass


def main():
    job_id = ensure_job()

    t = threading.Thread(target=hold_exclusive, args=(6.0,), daemon=True)
    t.start()

    # wait a moment for the exclusive to be taken
    time.sleep(0.5)

    # This should trigger the retry path in _exec_with_retry/_commit_with_retry
    # provide some context so the retry event records relevant metadata
    attempt_update(job_id)

    # show recent retry_events
    con = db._con()
    try:
        rows = con.execute(
            "SELECT id, job_id, event_ts, op, substr(message,1,200) as msg FROM retry_events ORDER BY event_ts DESC LIMIT 10"
        ).fetchall()
        print("\nrecent retry_events:")
        for r in rows:
            print(dict(r))

        rows = con.execute("SELECT id, url, retry_count FROM jobs WHERE retry_count IS NOT NULL AND retry_count>0 ORDER BY retry_count DESC LIMIT 10").fetchall()
        print("\njobs with retry_count:")
        for r in rows:
            print(dict(r))
    finally:
        con.close()


if __name__ == '__main__':
    main()
