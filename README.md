# Streaming Pipeline Monitor

A data pipeline that checks its own data, plus an AI agent that investigates what went wrong.

The pipeline loads daily streaming events into SQLite. Fixed Python and SQL rules find data quality problems. A LangGraph agent then uses read-only tools to look up evidence and writes an incident report with a likely cause and next steps.

All data is synthetic. Six faults are added on purpose so the checks and the agent can be tested against a known answer key.

![Dashboard showing an incident report for December 12](docs/dashboard.png)

## How it works

1. **Generate:** create 14 days of events, with six known faults.
2. **ETL:** clean each file, set bad rows aside with a reason, load SQLite, and log every run.
3. **Check:** flag failed runs, high rejection rates, and counts far from the recent median.
4. **Investigate:** the agent chooses which tools to call, then writes a structured report.
5. **Review:** a Streamlit dashboard shows the issues next to the agent's report.

See [docs/architecture.md](docs/architecture.md) for a diagram and the main design decisions.

## Tech stack

Python, Pandas, SQL, SQLite, LangGraph, OpenAI API, Streamlit, pytest

## Run it yourself

You need Python 3.11 or newer. The agent step also needs an [OpenAI API key](https://platform.openai.com/api-keys) with credits.

```bash
git clone https://github.com/shreyad41/streaming-pipeline-agent.git
cd streaming-pipeline-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then put your OpenAI key in .env

python -m src.generate_data
python -m src.etl
python -m src.quality_checks
python -m src.agent          # calls the OpenAI API
streamlit run app.py
```

December 11 is meant to fail during the ETL step, because its file has a renamed column.

## Results

The checks flagged all six faulty days and none of the eight clean ones. I wrote both the faults and the rules, so this shows that the checks work as designed, not how they would perform on real data.

I compared one agent report per day with the answer key by hand:

| Day | Fault added | Agent found the right problem? |
| --- | --- | --- |
| Dec 6 | Missing content IDs | Yes |
| Dec 8 | Duplicate events | Yes |
| Dec 9 | Misspelled event type | Yes |
| Dec 11 | Renamed column | Yes |
| Dec 12 | Feed stopped early | Yes |
| Dec 14 | Missing ad impressions | Yes |

In that run, it named the right problem on all six days and called all four tools each time. LLM output varies between runs, so a person should review each report before acting on it.

## Tests

```bash
python -m pytest
```

The 21 tests use temporary databases and a fake model, so they are free to run and need no API key.

## Limitations

- The data is small, and events are spread evenly through the day, unlike real viewing.
- Each faulty day has one fault. Real incidents can overlap.
- The baseline ignores weekly patterns, and the alert limits were chosen by hand.
- The agent can only see data inside the pipeline, so it cannot confirm causes in outside systems.
