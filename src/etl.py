"""Read the raw CSV files, clean them, and load them into SQLite."""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from src import config, database

logger = logging.getLogger("etl")

EVENT_COLUMNS = ["event_id", "event_type", "event_timestamp", "customer_id", "content_id"]


class SchemaError(Exception):
    """The file does not have the columns we expect."""


def extract(path: Path) -> pd.DataFrame:
    """Read one CSV file, keeping every value as text."""
    return pd.read_csv(path, dtype=str)


def check_columns(events: pd.DataFrame) -> None:
    """Stop the run if the file's columns are not the ones we expect."""
    missing = sorted(set(EVENT_COLUMNS) - set(events.columns))
    unexpected = sorted(set(events.columns) - set(EVENT_COLUMNS))
    if missing or unexpected:
        raise SchemaError(f"missing columns: {missing}, unexpected columns: {unexpected}")
def transform(events: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split rows into clean and rejected, and add date columns to the clean ones."""
    events = events.copy()
    timestamps = pd.to_datetime(events["event_timestamp"], errors="coerce")

    events["reason"] = None
    events.loc[events["event_id"].duplicated(), "reason"] = "duplicate event_id"
    events.loc[~events["event_type"].isin(config.VALID_EVENT_TYPES), "reason"] = "invalid event_type"
    events.loc[timestamps.isna(), "reason"] = "invalid event_timestamp"
    for column in ["event_id", "customer_id", "content_id"]:
        events.loc[events[column].isna(), "reason"] = f"missing {column}"

    is_clean = events["reason"].isna()
    rejected = events[~is_clean]
    clean = events[is_clean].drop(columns="reason")
    clean["event_date"] = timestamps[is_clean].dt.strftime("%Y-%m-%d")
    clean["event_hour"] = timestamps[is_clean].dt.hour
    return clean, rejected

def load(connection: sqlite3.Connection, file_date: str,
         clean: pd.DataFrame, rejected: pd.DataFrame) -> None:
    """Replace this file's rows in one transaction."""
    clean_rows = clean[EVENT_COLUMNS + ["event_date", "event_hour"]].values.tolist()
    rejected_rows = rejected[EVENT_COLUMNS + ["reason"]].values.tolist()
    with connection:
        connection.execute("DELETE FROM events WHERE file_date = ?", (file_date,))
        connection.execute("DELETE FROM rejected_events WHERE file_date = ?", (file_date,))
        connection.executemany(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [[file_date, *row] for row in clean_rows],
        )
        connection.executemany(
            "INSERT INTO rejected_events VALUES (?, ?, ?, ?, ?, ?, ?)",
            [[file_date, *row] for row in rejected_rows],
        )


def load_catalog(connection: sqlite3.Connection, path: Path) -> None:
    """Load the list of titles."""
    catalog = extract(path)
    with connection:
        connection.executemany(
            "INSERT OR REPLACE INTO content_catalog VALUES (?, ?, ?)",
            catalog[["content_id", "title", "genre"]].values.tolist(),
        )

def run_file(connection: sqlite3.Connection, path: Path) -> str:
    """Process one daily file, record the run, and return its status."""
    file_date = path.stem.removeprefix("events_")
    started_at = datetime.now().isoformat(timespec="seconds")
    rows_read = rows_loaded = rows_rejected = 0
    status, error_message = "success", None

    try:
        events = extract(path)
        rows_read = len(events)
        check_columns(events)
        clean, rejected = transform(events)
        load(connection, file_date, clean, rejected)
        rows_loaded, rows_rejected = len(clean), len(rejected)
        logger.info("%s: read %d, loaded %d, rejected %d",
                    file_date, rows_read, rows_loaded, rows_rejected)
    except (SchemaError, sqlite3.Error, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        status, error_message = "failed", str(error)
        logger.error("%s: failed, %s", file_date, error)

    with connection:
        connection.execute(
            """INSERT INTO pipeline_runs
               (file_date, started_at, status, rows_read, rows_loaded, rows_rejected, error_message)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (file_date, started_at, status, rows_read, rows_loaded, rows_rejected, error_message),
        )
    return status


def main() -> None:
    config.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(config.LOG_PATH), logging.StreamHandler()],
    )
    paths = sorted(config.RAW_DIR.glob("events_*.csv"))
    if not paths:
        raise SystemExit("No raw files found. Run python -m src.generate_data first.")

    connection = database.connect()
    load_catalog(connection, config.RAW_DIR / "content_catalog.csv")
    statuses = [run_file(connection, path) for path in paths]
    connection.close()
    logger.info("Finished: %d succeeded, %d failed",
                statuses.count("success"), statuses.count("failed"))


if __name__ == "__main__":
    main()
