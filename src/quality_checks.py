"""Look for data problems with fixed rules and save them as issues."""
import sqlite3

import pandas as pd

from src import database

REJECTED_WARNING = 0.01    # flag a reason that rejects more than 1% of a day's rows
REJECTED_CRITICAL = 0.05
CHANGE_WARNING = 0.30      # flag a count that moves more than 30% from normal
CHANGE_CRITICAL = 0.60
BASELINE_DAYS = 7
MIN_BASELINE_DAYS = 3

ISSUE_COLUMNS = ["file_date", "check_name", "severity", "observed", "expected", "details"]

FAILED_RUNS_SQL = """
SELECT file_date, error_message
FROM pipeline_runs
WHERE run_id IN (SELECT MAX(run_id) FROM pipeline_runs GROUP BY file_date)
  AND status = 'failed'
"""

REJECTED_ROWS_SQL = """
SELECT rejected.file_date,
       rejected.reason,
       COUNT(*) AS row_count,
       1.0 * COUNT(*) / runs.rows_read AS share
FROM rejected_events AS rejected
JOIN pipeline_runs AS runs ON runs.file_date = rejected.file_date
WHERE runs.run_id IN (SELECT MAX(run_id) FROM pipeline_runs GROUP BY file_date)
GROUP BY rejected.file_date, rejected.reason, runs.rows_read
HAVING 1.0 * COUNT(*) / runs.rows_read > ?
"""

DAILY_COUNTS_SQL = """
SELECT file_date,
       COUNT(*) AS total_events,
       SUM(CASE WHEN event_type = 'content_view' THEN 1 ELSE 0 END) AS content_views,
       SUM(CASE WHEN event_type = 'ad_impression' THEN 1 ELSE 0 END) AS ad_impressions
FROM events
GROUP BY file_date
ORDER BY file_date
"""
def find_failed_runs(connection: sqlite3.Connection) -> list[dict]:
    """Report every file whose most recent run failed."""
    issues = []
    for file_date, error_message in connection.execute(FAILED_RUNS_SQL):
        issues.append({
            "file_date": file_date,
            "check_name": "failed_run",
            "severity": "critical",
            "observed": None,
            "expected": None,
            "details": f"Run failed and loaded no rows: {error_message}",
        })
    return issues


def find_rejected_rows(connection: sqlite3.Connection) -> list[dict]:
    """Report days where one reason rejected too many rows."""
    issues = []
    for file_date, reason, row_count, share in connection.execute(REJECTED_ROWS_SQL, (REJECTED_WARNING,)):
        issues.append({
            "file_date": file_date,
            "check_name": "rejected_rows",
            "severity": "critical" if share > REJECTED_CRITICAL else "warning",
            "observed": round(share, 3),
            "expected": REJECTED_WARNING,
            "details": f"{row_count} rows ({share:.1%}) rejected: {reason}",
        })
    return issues
def find_count_changes(connection: sqlite3.Connection) -> list[dict]:
    """Report days where a count is far from its recent normal level."""
    daily = pd.read_sql_query(DAILY_COUNTS_SQL, connection)
    issues = []
    for metric in ["total_events", "content_views", "ad_impressions"]:
        previous_days = daily[metric].shift(1)
        baseline = previous_days.rolling(BASELINE_DAYS, min_periods=MIN_BASELINE_DAYS).median()
        change = (daily[metric] - baseline) / baseline

        for row in daily.index[change.abs() > CHANGE_WARNING]:
            direction = "above" if change[row] > 0 else "below"
            issues.append({
                "file_date": daily.loc[row, "file_date"],
                "check_name": f"{metric}_change",
                "severity": "critical" if abs(change[row]) > CHANGE_CRITICAL else "warning",
                "observed": float(daily.loc[row, metric]),
                "expected": float(baseline[row]),
                "details": f"{metric} was {daily.loc[row, metric]}, "
                           f"{abs(change[row]):.0%} {direction} the recent median of {baseline[row]:.0f}",
            })
    return issues
def run_checks(connection: sqlite3.Connection) -> list[dict]:
    """Run every check and replace the saved issues with the new results."""
    issues = (
        find_failed_runs(connection)
        + find_rejected_rows(connection)
        + find_count_changes(connection)
    )
    issues.sort(key=lambda issue: issue["file_date"])
    with connection:
        connection.execute("DELETE FROM quality_issues")
        connection.executemany(
            """INSERT INTO quality_issues
               (file_date, check_name, severity, observed, expected, details)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [[issue[column] for column in ISSUE_COLUMNS] for issue in issues],
        )
    return issues


def main() -> None:
    connection = database.connect()
    issues = run_checks(connection)
    connection.close()
    for issue in issues:
        print(f"{issue['file_date']}  {issue['severity']:<8}  {issue['details']}")
    print(f"Found {len(issues)} issues on {len({issue['file_date'] for issue in issues})} days")


if __name__ == "__main__":
    main()
