"""Streamlit dashboard for pipeline runs, data quality issues and incident reports."""
import json

import pandas as pd
import streamlit as st

from src import config, database

LATEST_RUNS_SQL = """
SELECT file_date, status, rows_read, rows_loaded, rows_rejected, error_message, started_at
FROM pipeline_runs
WHERE run_id IN (SELECT MAX(run_id) FROM pipeline_runs GROUP BY file_date)
ORDER BY file_date
"""

DAILY_COUNTS_SQL = """
SELECT file_date,
       SUM(CASE WHEN event_type = 'content_view' THEN 1 ELSE 0 END) AS "Content views",
       SUM(CASE WHEN event_type = 'ad_impression' THEN 1 ELSE 0 END) AS "Ad impressions"
FROM events
GROUP BY file_date
"""

ISSUES_SQL = "SELECT file_date, severity, check_name, details FROM quality_issues ORDER BY issue_id"
REPORTS_SQL = "SELECT * FROM incident_reports"

STATUS_LABELS = {"success": "✅ Success", "failed": "❌ Failed"}
SEVERITY_LABELS = {"critical": "🔴 Critical", "warning": "🟡 Warning"}


def load_tables() -> dict[str, pd.DataFrame]:
    """Read everything the dashboard shows, using a read-only connection."""
    connection = database.connect_read_only(config.DB_PATH)
    try:
        return {
            "runs": pd.read_sql_query(LATEST_RUNS_SQL, connection),
            "counts": pd.read_sql_query(DAILY_COUNTS_SQL, connection),
            "issues": pd.read_sql_query(ISSUES_SQL, connection),
            "reports": pd.read_sql_query(REPORTS_SQL, connection),
        }
    finally:
        connection.close()

def show_summary(runs: pd.DataFrame, issues: pd.DataFrame) -> None:
    """Show the four headline numbers."""
    files, loaded, rejected, found = st.columns(4)
    files.metric("Files loaded", f"{(runs['status'] == 'success').sum()} of {len(runs)}")
    loaded.metric("Rows loaded", f"{runs['rows_loaded'].sum():,}")
    rejected.metric("Rows rejected", f"{runs['rows_rejected'].sum():,}")
    found.metric("Issues found", len(issues))


def show_daily_counts(runs: pd.DataFrame, counts: pd.DataFrame) -> None:
    """Chart events per day, leaving a gap on days that did not load."""
    st.subheader("Events per day")
    daily = runs[["file_date"]].merge(counts, on="file_date", how="left")
    daily["file_date"] = pd.to_datetime(daily["file_date"])
    st.line_chart(
        daily,
        x="file_date",
        y=["Content views", "Ad impressions"],
        x_label="",
        y_label="Events",
        color=["#257de0", "#f47230"],
    )
    st.caption("A gap means the file for that day failed to load.")

def show_runs(runs: pd.DataFrame) -> None:
    """List the latest run for each file, with any error."""
    st.subheader("Pipeline runs")
    table = runs.assign(status=runs["status"].map(STATUS_LABELS))
    table.columns = ["Date", "Status", "Read", "Loaded", "Rejected", "Error", "Started"]
    st.dataframe(table, hide_index=True)


def show_investigation(issues: pd.DataFrame, reports: pd.DataFrame) -> None:
    """Show the issues and the agent's report for one chosen day."""
    st.subheader("Investigate a day")
    if issues.empty:
        st.success("The checks found no issues.")
        return

    file_date = st.selectbox("Day with issues", issues["file_date"].unique())
    st.markdown("**What the checks found**")
    for issue in issues[issues["file_date"] == file_date].itertuples():
        st.markdown(f"- {SEVERITY_LABELS[issue.severity]}: {issue.details}")

    matching = reports[reports["file_date"] == file_date]
    if matching.empty:
        st.info(f"No report yet. Run: python -m src.agent {file_date}")
        return

    report = matching.iloc[0]
    with st.container(border=True):
        st.markdown("**AI incident report**")
        st.write(report["summary"])
        st.markdown(f"**Likely cause** ({report['confidence']} confidence)")
        st.write(report["likely_cause"])
        evidence, actions = st.columns(2)
        evidence.markdown("**Evidence**")
        for fact in json.loads(report["evidence"]):
            evidence.markdown(f"- {fact}")
        actions.markdown("**Recommended actions**")
        for action in json.loads(report["recommended_actions"]):
            actions.markdown(f"- {action}")
        tools = ", ".join(json.loads(report["tools_used"])) or "none"
        st.caption(f"Written by AI on {report['created_at']}. Check it before acting. Tools used: {tools}")

def main() -> None:
    st.set_page_config(page_title="Pipeline monitor", page_icon="📊", layout="wide")
    st.title("Streaming pipeline monitor")
    if not config.DB_PATH.exists():
        st.warning("No database yet. Run: python -m src.etl")
        return

    tables = load_tables()
    if tables["runs"].empty:
        st.warning("No pipeline runs yet. Run: python -m src.etl")
        return

    st.caption(f"Synthetic data. Last pipeline run: {tables['runs']['started_at'].max()}")
    show_summary(tables["runs"], tables["issues"])
    show_investigation(tables["issues"], tables["reports"])
    show_daily_counts(tables["runs"], tables["counts"])
    show_runs(tables["runs"])


main()
