"""Create the SQLite tables and open connections to them."""
import sqlite3
from pathlib import Path

from src import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS content_catalog (
    content_id TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    genre      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    file_date       TEXT NOT NULL,
    event_id        TEXT PRIMARY KEY,
    event_type      TEXT NOT NULL,
    event_timestamp TEXT NOT NULL,
    customer_id     TEXT NOT NULL,
    content_id      TEXT NOT NULL,
    event_date      TEXT NOT NULL,
    event_hour      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS rejected_events (
    file_date       TEXT NOT NULL,
    event_id        TEXT,
    event_type      TEXT,
    event_timestamp TEXT,
    customer_id     TEXT,
    content_id      TEXT,
    reason          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    file_date     TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    status        TEXT NOT NULL,
    rows_read     INTEGER NOT NULL,
    rows_loaded   INTEGER NOT NULL,
    rows_rejected INTEGER NOT NULL,
    error_message TEXT
);
CREATE TABLE IF NOT EXISTS quality_issues (
    issue_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    file_date  TEXT NOT NULL,
    check_name TEXT NOT NULL,
    severity   TEXT NOT NULL,
    observed   REAL,
    expected   REAL,
    details    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incident_reports (
    file_date           TEXT PRIMARY KEY,
    created_at          TEXT NOT NULL,
    summary             TEXT NOT NULL,
    likely_cause        TEXT NOT NULL,
    confidence          TEXT NOT NULL,
    evidence            TEXT NOT NULL,
    recommended_actions TEXT NOT NULL,
    tools_used          TEXT NOT NULL
);
"""


def connect(db_path: Path = config.DB_PATH) -> sqlite3.Connection:
    """Open the database, creating the file and tables if they are missing."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.executescript(SCHEMA)
    return connection

def connect_read_only(db_path: Path = config.DB_PATH) -> sqlite3.Connection:
    """Open the database so that any attempt to change it fails."""
    connection = sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection
