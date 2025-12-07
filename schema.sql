-- Schema definition for the IT‑JOBS backend
--
-- This file defines the structure of the ``jobs`` table used by
-- ``backend/server.py``.  You can apply this schema manually to a
-- SQLite database with ``sqlite3 jobs.db < schema.sql`` if you wish
-- to initialise the database outside of the FastAPI startup hook.

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    job_title TEXT NOT NULL,
    company TEXT NOT NULL,
    logo_url TEXT,
    country TEXT,
    location TEXT NOT NULL,
    skills TEXT NOT NULL,
    salary TEXT,
    source TEXT,
    job_link TEXT,
    description TEXT
);