import pytest
from streamlit.testing.v1 import AppTest

from src import agent, config, database


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", path)
    return path


@pytest.fixture
def connection(db_path):
    """A database with one bad day."""
    connection = database.connect(db_path)
    with connection:
        connection.execute(
            """INSERT INTO pipeline_runs
               (file_date, started_at, status, rows_read, rows_loaded, rows_rejected)
               VALUES ('2026-12-12', '2026-12-24T19:00:00', 'success', 304, 304, 0)"""
        )
        connection.execute(
            """INSERT INTO quality_issues (file_date, check_name, severity, details)
               VALUES ('2026-12-12', 'total_events_change', 'critical', 'total_events was 304')"""
        )
    return connection


def open_app():
    app = AppTest.from_file(str(config.PROJECT_ROOT / "app.py")).run()
    assert not app.exception
    return app


def test_missing_database_shows_what_to_run(db_path):
    app = open_app()
    assert "python -m src.etl" in app.warning[0].value


def test_day_without_a_report_shows_what_to_run(connection):
    app = open_app()
    assert "python -m src.agent 2026-12-12" in app.info[0].value


def test_saved_report_is_shown(connection):
    report = agent.IncidentReport(
        summary="The feed stopped early.",
        likely_cause="The source stopped sending events.",
        confidence="medium",
        evidence=["Last event at 07:20"],
        recommended_actions=["Ask the source team to resend the file"],
    )
    agent.save_report(connection, "2026-12-12", report, ["get_time_coverage"])
    text = [element.value for element in open_app().markdown]
    assert "The source stopped sending events." in text
    assert "- Last event at 07:20" in text
