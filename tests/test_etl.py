import pandas as pd

from src import database, etl


def make_rows():
    return pd.DataFrame(
        [
            ["E1", "content_view", "2026-12-01T10:15:00", "U1", "C001"],
            ["E1", "content_view", "2026-12-01T10:15:00", "U1", "C001"],
            ["E2", "ad_impresion", "2026-12-01T11:00:00", "U2", "C001"],
            ["E3", "ad_click", "2026-12-01T12:00:00", "U3", None],
            ["E4", "ad_click", "not a time", "U4", "C002"],
        ],
        columns=etl.EVENT_COLUMNS,
    )


def test_transform_separates_bad_rows():
    clean, rejected = etl.transform(make_rows())
    assert clean["event_id"].tolist() == ["E1"]
    assert clean["event_hour"].tolist() == [10]
    assert rejected["reason"].tolist() == [
        "duplicate event_id",
        "invalid event_type",
        "missing content_id",
        "invalid event_timestamp",
    ]


def test_running_twice_does_not_double_the_rows(tmp_path):
    path = tmp_path / "events_2026-12-01.csv"
    make_rows().to_csv(path, index=False)
    connection = database.connect(tmp_path / "test.db")

    assert etl.run_file(connection, path) == "success"
    assert etl.run_file(connection, path) == "success"

    assert connection.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM rejected_events").fetchone()[0] == 4
    assert connection.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0] == 2


def test_renamed_column_fails_the_run_and_loads_nothing(tmp_path):
    path = tmp_path / "events_2026-12-01.csv"
    make_rows().rename(columns={"customer_id": "user_id"}).to_csv(path, index=False)
    connection = database.connect(tmp_path / "test.db")

    assert etl.run_file(connection, path) == "failed"

    message = connection.execute("SELECT error_message FROM pipeline_runs").fetchone()[0]
    assert "user_id" in message
    assert connection.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
