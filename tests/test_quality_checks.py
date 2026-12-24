import pytest

from src import database, quality_checks


@pytest.fixture
def connection(tmp_path):
    return database.connect(tmp_path / "test.db")


def add_events(connection, day, views, impressions):
    """Add one day with the given number of views and impressions."""
    file_date = f"2026-12-{day:02d}"
    event_types = ["content_view"] * views + ["ad_impression"] * impressions
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?, ?, 'U1', 'C001', ?, 0)",
        [(file_date, f"{file_date}-{number}", event_type, f"{file_date}T00:00:00", file_date)
         for number, event_type in enumerate(event_types)],
    )


def add_run(connection, status, rows_read, error_message=None):
    connection.execute(
        """INSERT INTO pipeline_runs
           (file_date, started_at, status, rows_read, rows_loaded, rows_rejected, error_message)
           VALUES ('2026-12-01', '', ?, ?, 0, 0, ?)""",
        (status, rows_read, error_message),
    )


def test_normal_days_raise_no_issues(connection):
    for day in range(1, 6):
        add_events(connection, day, views=60, impressions=40)
    assert quality_checks.run_checks(connection) == []


def test_drop_in_impressions_is_found_when_total_looks_normal(connection):
    for day in range(1, 5):
        add_events(connection, day, views=80, impressions=20)
    add_events(connection, 5, views=80, impressions=2)
    issues = quality_checks.run_checks(connection)
    assert [issue["check_name"] for issue in issues] == ["ad_impressions_change"]
    assert issues[0]["severity"] == "critical"


def test_rejected_rows_are_flagged_only_above_the_limit(connection):
    add_run(connection, "success", rows_read=1000)
    insert = "INSERT INTO rejected_events (file_date, reason) VALUES ('2026-12-01', ?)"
    connection.executemany(insert, [("missing content_id",)] * 20)
    connection.executemany(insert, [("duplicate event_id",)] * 5)
    issues = quality_checks.run_checks(connection)
    assert len(issues) == 1
    assert "missing content_id" in issues[0]["details"]


def test_fixed_file_no_longer_counts_as_failed(connection):
    add_run(connection, "failed", rows_read=100, error_message="missing columns")
    assert len(quality_checks.find_failed_runs(connection)) == 1
    add_run(connection, "success", rows_read=100)
    assert quality_checks.find_failed_runs(connection) == []
