import json

import pytest
from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError

from src import agent, config, database

REPORT = agent.IncidentReport(
    summary="The feed stopped early.",
    likely_cause="The source stopped sending events.",
    confidence="medium",
    evidence=["Last event at 07:20"],
    recommended_actions=["Ask the source team to resend the file"],
)


def ask_for_tool(file_date):
    return AIMessage("", tool_calls=[{"name": "get_time_coverage", "args": {"file_date": file_date}, "id": "call-1"}])


class FakeModel:
    """Stands in for the LLM: gives prepared replies and records what it was sent."""

    def __init__(self, replies):
        self.replies = iter(replies)
        self.received = []

    def bind_tools(self, tools):
        return self

    def with_structured_output(self, schema):
        return FakeModel([REPORT])

    def invoke(self, messages):
        self.received.append(messages)
        return next(self.replies)


@pytest.fixture
def connection(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", path)
    return database.connect(path)


def test_agent_runs_the_tool_and_sends_the_result_back(connection):
    model = FakeModel([ask_for_tool("2026-12-12"), AIMessage("Done")])
    report, tools_used = agent.investigate_day(agent.build_agent(model), "2026-12-12", ["count dropped"])
    assert report == REPORT
    assert tools_used == ["get_time_coverage"]
    assert "hours_with_events" in model.received[1][-1].content


def test_bad_tool_input_is_reported_to_the_model(connection):
    model = FakeModel([ask_for_tool("yesterday"), AIMessage("Done")])
    agent.investigate_day(agent.build_agent(model), "2026-12-12", ["count dropped"])
    assert model.received[1][-1].status == "error"


def test_agent_stops_if_it_never_finishes(connection):
    model = FakeModel(ask_for_tool("2026-12-12") for _ in range(100))
    with pytest.raises(GraphRecursionError):
        agent.investigate_day(agent.build_agent(model), "2026-12-12", ["count dropped"])


def test_saving_twice_keeps_one_report_per_day(connection):
    agent.save_report(connection, "2026-12-12", REPORT, ["get_time_coverage"])
    agent.save_report(connection, "2026-12-12", REPORT, ["get_time_coverage"])
    rows = connection.execute("SELECT evidence FROM incident_reports").fetchall()
    assert len(rows) == 1
    assert json.loads(rows[0][0]) == REPORT.evidence
