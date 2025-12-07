"""
FastAPI backend for the IT‑JOBS agent
--------------------------------------

This module implements a simple REST API for serving job listings to the
frontend application.  The API is built using FastAPI and stores job
metadata in a SQLite database.  At startup the application will create
the database schema if it does not already exist and seed the database
with a handful of example records.  The frontend can then fetch jobs
via HTTP on ``/jobs`` and retrieve a single job on ``/jobs/{job_id}``.

Running the server
===================

You can run this server with Uvicorn:

::

    python3 backend/server.py

This will launch the API on ``http://localhost:8000``.  If you are
running the React/Vite frontend on port 3000 the CORS middleware
configuration below will allow cross‑origin requests to this API.

The database file ``jobs.db`` will be created in the current working
directory if it does not exist.  You can customise the initial set of
jobs by editing the ``seed_jobs`` list below or by executing your own
inserts via the SQLite shell.

"""

from __future__ import annotations

import sqlite3
import os
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Load environment variables from a .env.local file in the project root if present.
# This uses python‑dotenv to populate os.environ before any database checks.
try:
    from dotenv import load_dotenv  # type: ignore
    # Locate the project root by going one level up from this file.  The
    # ``.env.local`` file resides in the root of the ``it‑jobs`` project.
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except Exception:
    # If python‑dotenv is not installed or loading fails, silently continue.
    pass

# Attempt to import the PostgreSQL driver.  This is optional; if the
# dependency is not installed, the application will fall back to the
# built‑in SQLite backend.  To use PostgreSQL, install ``psycopg2``
# (or ``psycopg2-binary``) and set the appropriate environment variables.
try:
    import psycopg2  # type: ignore
except ImportError:
    psycopg2 = None  # type: ignore


# ---------------------------------------------------------------------------
# Database utilities
# ---------------------------------------------------------------------------

# Name of the tables to query depending on the backend.  When using the
# SQLite fallback we continue to populate and query the ``jobs`` table.  When
# using PostgreSQL (e.g. against your Neon database) we query from the
# ``glassdoor`` table.  Adjust ``POSTGRES_TABLE`` if your actual table name
# differs.  This allows the API to seamlessly switch between local and
# remote data sources.
SQLITE_TABLE = "jobs"
POSTGRES_TABLE = "glassdoor"

DB_PATH = Path(__file__).resolve().with_name("jobs.db")

# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------

# Read PostgreSQL credentials from environment variables.  If all
# variables are provided and the driver is available, the server will
# connect to PostgreSQL instead of SQLite.  These variables can be
# supplied in ``.env.local`` and loaded by your process manager.
POSTGRES_CONFIG = {
    "host": os.getenv("POSTGRES_HOST"),
    "port": os.getenv("POSTGRES_PORT"),
    "user": os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
    "dbname": os.getenv("POSTGRES_DB"),
}

def _use_postgres() -> bool:
    """Return True if a full PostgreSQL configuration is present and the
    psycopg2 driver is available."""
    return psycopg2 is not None and all(POSTGRES_CONFIG.values())


def get_connection():
    """
    Obtain a database connection.  If PostgreSQL credentials are set and
    the ``psycopg2`` driver is available, a Postgres connection is
    returned.  Otherwise, a SQLite connection is used.

    The returned connection must be closed by the caller.
    """
    if _use_postgres():
        # psycopg2 uses different parameter names for dbname and password
        return psycopg2.connect(
            host=POSTGRES_CONFIG["host"],
            port=int(POSTGRES_CONFIG.get("port") or 5432),
            user=POSTGRES_CONFIG["user"],
            password=POSTGRES_CONFIG["password"],
            dbname=POSTGRES_CONFIG["dbname"],
        )
    else:
        # Fallback to SQLite
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn


def init_db() -> None:
    """Initialise the database schema and seed initial job data if needed.

    When running against a remote PostgreSQL database, this function
    creates the ``jobs`` table if it does not already exist but does not
    insert any seed records.  The assumption is that a managed
    PostgreSQL instance will already contain real vacancy data.  When
    using the default SQLite database, the table is created and five
    example jobs are inserted on first run.
    """
    conn = get_connection()
    cur = conn.cursor()
    # Determine whether we are using PostgreSQL.  We always create the
    # table if it does not exist to ensure schema consistency.  The
    # SQLite schema uses AUTOINCREMENT while PostgreSQL uses SERIAL for
    # primary keys.
    if _use_postgres():
        # When using a remote PostgreSQL database we do not attempt to create
        # any tables.  The expectation is that the ``glassdoor`` table
        # already exists and contains data.  Therefore we simply close the
        # connection and return.
        conn.close()
        return
    else:
        cur.execute(
            """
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
            )
            """
        )
        # Seed initial data only for SQLite
        cur.execute("SELECT COUNT(*) FROM jobs")
        (count,) = cur.fetchone()
        if count == 0:
            seed_jobs = [
                {
                    "date": "2023-10-25",
                    "job_title": "Senior Frontend Engineer",
                    "company": "TechFlow Solutions",
                    "logo_url": "https://picsum.photos/50/50?random=1",
                    "country": "USA",
                    "location": "San Francisco, CA (Remote)",
                    "skills": ["React", "TypeScript", "Tailwind", "Performance Optimization"],
                    "salary": "$140k - $180k",
                    "source": "Glassdoor",
                    "job_link": "#",
                    "description": (
                        "We are looking for a Senior Frontend Engineer to lead our UI architecture."
                        " You will work with React, TypeScript, and modern build tools."
                        " Experience with AI integration is a plus."
                    ),
                },
                {
                    "date": "2023-10-24",
                    "job_title": "AI Solutions Architect",
                    "company": "Nebula AI",
                    "logo_url": "https://picsum.photos/50/50?random=2",
                    "country": "UK",
                    "location": "London",
                    "skills": ["Python", "LLMs", "RAG", "LangChain", "PostgreSQL"],
                    "salary": "£90k - £120k",
                    "source": "Indeed",
                    "job_link": "#",
                    "description": (
                        "Join Nebula AI to build the next generation of enterprise agents."
                        " You will design RAG pipelines and orchestrate multi‑agent systems using LangGraph."
                    ),
                },
                {
                    "date": "2023-10-26",
                    "job_title": "Full Stack Developer",
                    "company": "GreenEnergy Corp",
                    "logo_url": "https://picsum.photos/50/50?random=3",
                    "country": "Germany",
                    "location": "Berlin",
                    "skills": ["Node.js", "React", "PostgreSQL", "Docker"],
                    "salary": "€70k - €95k",
                    "source": "LinkedIn",
                    "job_link": "#",
                    "description": (
                        "Help us build sustainable energy management dashboards."
                        " Full stack responsibility from database design to UI implementation."
                    ),
                },
                {
                    "date": "2023-10-23",
                    "job_title": "Product Designer",
                    "company": "Creative Box",
                    "logo_url": "https://picsum.photos/50/50?random=4",
                    "country": "Canada",
                    "location": "Toronto",
                    "skills": ["Figma", "UX Research", "Prototyping", "Design Systems"],
                    "salary": "$90k - $110k CAD",
                    "source": "Glassdoor",
                    "job_link": "#",
                    "description": "We need a visionary Product Designer to shape the future of our creative tools suite.",
                },
                {
                    "date": "2023-10-27",
                    "job_title": "DevOps Engineer",
                    "company": "ScaleUp Inc",
                    "logo_url": "https://picsum.photos/50/50?random=5",
                    "country": "USA",
                    "location": "Austin, TX",
                    "skills": ["AWS", "Kubernetes", "Terraform", "CI/CD"],
                    "salary": "$130k - $160k",
                    "source": "BuiltIn",
                    "job_link": "#",
                    "description": (
                        "Scale our infrastructure to handle millions of requests."
                        " Expertise in AWS and Kubernetes is mandatory."
                    ),
                },
            ]
            # Insert each seed record using SQLite parameter style
            for job in seed_jobs:
                cur.execute(
                    """
                    INSERT INTO jobs (date, job_title, company, logo_url, country, location, skills, salary, source, job_link, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job["date"],
                        job["job_title"],
                        job["company"],
                        job["logo_url"],
                        job["country"],
                        job["location"],
                        ",".join(job["skills"]),
                        job.get("salary"),
                        job.get("source"),
                        job.get("job_link"),
                        job.get("description"),
                    ),
                )
        conn.commit()
        conn.close()
        return


# ---------------------------------------------------------------------------
# Pydantic models for request/response
# ---------------------------------------------------------------------------

class JobIn(BaseModel):
    """Pydantic model used to create or update a job via the API."""

    date: str
    job_title: str = Field(..., alias="job_title")
    company: str
    logo_url: Optional[str] = None
    country: Optional[str] = None
    location: str
    skills: List[str]
    salary: Optional[str] = None
    source: Optional[str] = None
    job_link: Optional[str] = None
    description: str


class JobOut(JobIn):
    """Model returned by the API which includes the job id."""

    id: int


# ---------------------------------------------------------------------------
# FastAPI application setup
# ---------------------------------------------------------------------------

app = FastAPI(title="IT‑JOBS Backend API", version="1.0.0")

# Allow the development frontend to access this API.  Adjust origins for
# production deployments as appropriate.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.on_event("startup")
def on_startup() -> None:
    """Initialise the database on application startup."""
    init_db()


# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

@app.get("/jobs", response_model=List[JobOut])
def list_jobs() -> List[JobOut]:
    """Return all jobs stored in the database.

    Jobs are returned in reverse insertion order (latest first) by default.
    """
    conn = get_connection()
    # Use a RealDictCursor for PostgreSQL so rows are returned as dicts.
    if _use_postgres():
        # psycopg2.extras is only imported if psycopg2 is available
        import psycopg2.extras  # type: ignore
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)  # type: ignore
    else:
        cur = conn.cursor()
    # Choose the appropriate table based on the backend
    table_name = POSTGRES_TABLE if _use_postgres() else SQLITE_TABLE
    cur.execute(f"SELECT * FROM {table_name} ORDER BY id DESC")
    rows = cur.fetchall()
    conn.close()
    jobs: List[JobOut] = []
    
    for row in rows:
        # ``row`` may be a mapping (for SQLite) or a dict (for Postgres).
        # Convert SQLite row objects to a dict for uniform access.
        row_dict = dict(row)
        # Convert date objects to ISO strings for Pydantic validation.  PostgreSQL
        # may return ``datetime.date`` objects whereas SQLite returns strings.
        date_val = row_dict.get("date")
        if date_val is not None and not isinstance(date_val, str):
            try:
                date_val = date_val.isoformat()
            except Exception:
                date_val = str(date_val)
        jobs.append(
            JobOut(
                id=row_dict["id"],
                date=date_val,
                job_title=row_dict.get("job_title"),
                company=row_dict.get("company"),
                logo_url=row_dict.get("logo_url"),
                country=row_dict.get("country"),
                location=row_dict.get("location"),
                skills=[s.strip() for s in (row_dict.get("skills") or "").split(",") if s.strip()],
                salary=row_dict.get("salary"),
                source=row_dict.get("source"),
                job_link=row_dict.get("job_link"),
                description=row_dict.get("description", ""),
            )
        )
    return jobs


@app.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int) -> JobOut:
    """Return a single job by its identifier."""
    conn = get_connection()
    if _use_postgres():
        import psycopg2.extras  # type: ignore
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)  # type: ignore
        placeholder = "%s"
    else:
        cur = conn.cursor()
        placeholder = "?"
    # Build the parameterised query with the correct placeholder syntax
    table_name = POSTGRES_TABLE if _use_postgres() else SQLITE_TABLE
    cur.execute(f"SELECT * FROM {table_name} WHERE id = {placeholder}", (job_id,))
    row = cur.fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    row_dict = dict(row)
    # Convert date to ISO string for Pydantic validation
    date_val = row_dict.get("date")
    if date_val is not None and not isinstance(date_val, str):
        try:
            date_val = date_val.isoformat()
        except Exception:
            date_val = str(date_val)
    return JobOut(
        id=row_dict["id"],
        date=date_val,
        job_title=row_dict.get("job_title"),
        company=row_dict.get("company"),
        logo_url=row_dict.get("logo_url"),
        country=row_dict.get("country"),
        location=row_dict.get("location"),
        skills=[s.strip() for s in (row_dict.get("skills") or "").split(",") if s.strip()],
        salary=row_dict.get("salary"),
        source=row_dict.get("source"),
        job_link=row_dict.get("job_link"),
        description=row_dict.get("description", ""),
    )


@app.post("/jobs", response_model=JobOut, status_code=201)
def create_job(job: JobIn) -> JobOut:
    """Create a new job entry in the database."""
    conn = get_connection()
    # Determine parameter placeholder syntax
    if _use_postgres():
        placeholder = "%s"
        # Use RealDictCursor for the returning id
        import psycopg2.extras  # type: ignore
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)  # type: ignore
    else:
        placeholder = "?"
        cur = conn.cursor()
    # Build dynamic placeholders string for 11 columns
    placeholders = ", ".join([placeholder] * 11)
    # Determine the table into which we insert new records.  We only allow
    # inserts into the local SQLite table; attempting to insert into the
    # remote ``glassdoor`` table may not be permitted or desired.  Feel free
    # to modify this behaviour if your remote database supports writes.
    table_name = POSTGRES_TABLE if _use_postgres() else SQLITE_TABLE
    sql = (
        f"INSERT INTO {table_name} (date, job_title, company, logo_url, country, location, "
        f"skills, salary, source, job_link, description) VALUES ("
        + placeholders
        + ")"
    )
    values = (
        job.date,
        job.job_title,
        job.company,
        job.logo_url,
        job.country,
        job.location,
        ",".join(job.skills),
        job.salary,
        job.source,
        job.job_link,
        job.description,
    )
    if _use_postgres():
        # For PostgreSQL, return the inserted row id
        cur.execute(sql + " RETURNING id", values)
        inserted = cur.fetchone()
        conn.commit()
        # inserted could be dict or mapping depending on cursor_factory
        job_id = dict(inserted)["id"]
    else:
        cur.execute(sql, values)
        conn.commit()
        job_id = cur.lastrowid
    conn.close()
    return JobOut(id=job_id, **job.dict())


# Main entry point for running with ``python server.py`` directly.  When
# using ``uvicorn``, this block is ignored and Uvicorn takes over.
if __name__ == "__main__":
    import uvicorn

    # When running this file directly (e.g. ``python server.py``), pass the
    # ``app`` object to Uvicorn.  Referencing ``backend.server:app`` will
    # fail if the script is executed from within the ``backend`` directory
    # because the ``backend`` package is no longer on the module search path.
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=True,
    )