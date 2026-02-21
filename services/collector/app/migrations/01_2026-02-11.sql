BEGIN;

ALTER TABLE jobs RENAME TO jobs_old;

CREATE TABLE jobs (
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

    -- flags
    is_saved INTEGER NOT NULL DEFAULT 0,
    has_applied INTEGER NOT NULL DEFAULT 0,

    -- salary columns (as in your existing DB)
    salary_min REAL,
    salary_max REAL,
    salary_currency TEXT,
    salary_period TEXT,
    salary_source TEXT,
    salary_raw TEXT
);

INSERT INTO jobs (
    url, source, company, title, location, posted_at, description, created_at, status,
    is_saved, has_applied,
    salary_min, salary_max, salary_currency, salary_period, salary_source, salary_raw
)
SELECT
    url, source, company, title, location, posted_at, description, created_at,
    COALESCE(status, 'new'),
    0, 0,
    salary_min, salary_max, salary_currency, salary_period, salary_source, salary_raw
FROM jobs_old;

DROP TABLE jobs_old;

COMMIT;
