"""Read-only tools the AI agent can use to investigate a day of data."""
from datetime import date

from langchain_core.tools import tool

from src import config, database

MAX_ROWS = 20


def run_query(sql: str, parameters: tuple = ()) -> list[dict]:
    """Run one fixed query and return a limited number of rows."""
    connection = database.connect_read_only(config.DB_PATH)
    try:
        rows = connection.execute(sql, parameters).fetchmany(MAX_ROWS)
        return [dict(row) for row in rows] or [{"message": "No rows found"}]
    finally:
        connection.close()


@tool
def get_pipeline_runs(file_date: date) -> list[dict]:
    """Get the most recent pipeline runs for one day, newest first.

    Shows the status, row counts and any error message.
    Use this first to see whether the file loaded.

    Args:
        file_date: The day to look up, as YYYY-MM-DD.
    """
    return run_query(
        """SELECT started_at, status, rows_read, rows_loaded, rows_rejected, error_message
           FROM pipeline_runs
           WHERE file_date = ?
           ORDER BY run_id DESC
           LIMIT 3""",
        (file_date.isoformat(),),
    )
@tool
def get_rejected_rows(file_date: date) -> list[dict]:
    """Get the reasons rows were rejected on one day, with a count and an example for each.

    Args:
        file_date: The day to look up, as YYYY-MM-DD.
    """
    return run_query(
        """SELECT reason,
                  COUNT(*) AS row_count,
                  COUNT(DISTINCT event_type) AS event_types_affected,
                  MIN(event_type) AS example_event_type,
                  MIN(event_id) AS example_event_id
           FROM rejected_events
           WHERE file_date = ?
           GROUP BY reason
           ORDER BY row_count DESC""",
        (file_date.isoformat(),),
    )


@tool
def get_daily_counts(file_date: date) -> list[dict]:
    """Compare event counts for one day with the seven loaded days before it.

    Use this to see whether every event type changed or only one.

    Args:
        file_date: The day to look up, as YYYY-MM-DD.
    """
    return run_query(
        """SELECT file_date,
                  COUNT(*) AS total_events,
                  SUM(CASE WHEN event_type = 'content_view' THEN 1 ELSE 0 END) AS content_views,
                  SUM(CASE WHEN event_type = 'ad_impression' THEN 1 ELSE 0 END) AS ad_impressions,
                  SUM(CASE WHEN event_type = 'ad_click' THEN 1 ELSE 0 END) AS ad_clicks
           FROM events
           WHERE file_date <= ?
           GROUP BY file_date
           ORDER BY file_date DESC
           LIMIT 8""",
        (file_date.isoformat(),),
    )


@tool
def get_time_coverage(file_date: date) -> list[dict]:
    """Get the first and last event times for one day, and how many hours have events.

    Use this to see whether the data stopped partway through the day.

    Args:
        file_date: The day to look up, as YYYY-MM-DD.
    """
    return run_query(
        """SELECT MIN(event_timestamp) AS first_event,
                  MAX(event_timestamp) AS last_event,
                  COUNT(DISTINCT event_hour) AS hours_with_events
           FROM events
           WHERE file_date = ?""",
        (file_date.isoformat(),),
    )


ALL_TOOLS = [get_pipeline_runs, get_rejected_rows, get_daily_counts, get_time_coverage]
