"""
Pinglet migration runner (SQLite).

Usage:
  python services/collector/app/scripts/migrate.py

How it works:
- Tracks applied migrations in a simple table.
- Runs *.sql files in services/collector/app/migrations in name order.

Docs:
- Add a new file: 003_something.sql
- Put SQL statements in it (SQLite syntax)
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # services/collector
MIGRATIONS_DIR = ROOT / "app/migrations"
DB_PATH = ROOT / "pinglet.db"  # adjust if your db lives elsewhere


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL UNIQUE,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )
    conn.commit()


def applied(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT filename FROM schema_migrations").fetchall()
    return {r[0] for r in rows}


def run_sql(conn: sqlite3.Connection, filename: str, sql: str) -> None:
    # Split on semicolons is error-prone; sqlite3 executescript is perfect for .sql files.
    conn.executescript(sql)
    conn.execute("INSERT INTO schema_migrations(filename) VALUES (?)", (filename,))
    conn.commit()


def main() -> None:
    if not MIGRATIONS_DIR.exists():
        raise SystemExit(f"Missing migrations dir: {MIGRATIONS_DIR}")

    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_table(conn)
        already = applied(conn)

        files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql"))
        if not files:
            print("No migrations found.")
            return

        for path in files:
            if path.name in already:
                continue

            sql = path.read_text(encoding="utf-8")
            print(f"Applying migration: {path.name}")
            try:
                run_sql(conn, path.name, sql)
            except sqlite3.OperationalError as e:
                # Helpful message for common "duplicate column" mistakes.
                raise RuntimeError(f"Migration failed: {path.name}\n{e}") from e

        print("Migrations complete.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
