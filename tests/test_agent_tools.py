import sqlite3

import pytest
from pydantic import ValidationError

from src import agent_tools, config, database


@pytest.fixture
def test_database(tmp_path, monkeypatch):
    """Point the tools at a small temporary database."""
    path = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", path)
    connection = database.connect(path)
    with connection:
        connection.executemany(
            "INSERT INTO events VALUES ('2026-12-01', ?, 'content_view', ?, 'U1', 'C001', '2026-12-01', ?)",
            [("E1", "2026-12-01T00:10:00", 0), ("E2", "2026-12-01T07:20:00", 7)],
        )
    connection.close()
    return path


def test_read_only_connection_refuses_changes(test_database):
    connection = database.connect_read_only(test_database)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        connection.execute("DELETE FROM events")


def test_time_coverage_shows_when_events_stopped(test_database):
    result = agent_tools.get_time_coverage.invoke({"file_date": "2026-12-01"})
    assert result == [{
        "first_event": "2026-12-01T00:10:00",
        "last_event": "2026-12-01T07:20:00",
        "hours_with_events": 2,
    }]


def test_tools_reject_input_that_is_not_a_date(test_database):
    attack = "2026-12-01' OR '1'='1"
    for investigation_tool in agent_tools.ALL_TOOLS:
        with pytest.raises(ValidationError):
            investigation_tool.invoke({"file_date": attack})


def test_empty_result_says_so(test_database):
    result = agent_tools.get_rejected_rows.invoke({"file_date": "2026-12-01"})
    assert result == [{"message": "No rows found"}]
