# Architecture

```mermaid
flowchart LR
    generator[Data generator] --> files[Daily CSV files]
    files --> etl[ETL pipeline]
    etl --> database[(SQLite)]
    database --> checks[Quality checks]
    checks -->|issues| database
    database -->|issues| agent[LangGraph agent]
    agent <-->|tool calls| tools[Read-only tools]
    tools -->|fixed queries| database
    agent -->|incident report| database
    database --> dashboard[Streamlit dashboard]
```

## Components

| File | Job |
| --- | --- |
| `src/generate_data.py` | Creates the synthetic events, the faults and the answer key |
| `src/etl.py` | Cleans and loads each file, and logs the run |
| `src/quality_checks.py` | Finds issues with fixed rules |
| `src/agent_tools.py` | Four read-only lookups the agent can request |
| `src/agent.py` | Runs the investigation loop and saves the report |
| `src/database.py` | Table definitions and connections |
| `app.py` | Shows saved results |

## Design decisions

**Rules find problems, and the LLM explains them.** Counting duplicates has one right answer, so code does it. Combining clues into a likely cause is where a language model helps.

**The agent cannot write SQL.** It picks from four tools and supplies only a date, which is validated. The tools use a read-only SQLite connection. The surrounding Python code saves the report, not the agent.

**Bad rows are kept.** Rejected rows go to `rejected_events` with a reason, so nothing disappears silently and the agent can use them as evidence.

**One bad file does not stop the rest.** If a file's columns change, its run is marked as failed, nothing from it is loaded, and the other days continue.

**Loads can be repeated safely.** Each load deletes and reinserts one file's rows in a single transaction, so rerunning a day does not create duplicates.

**The baseline is a median.** Each day is compared with the median of up to seven earlier loaded days, so one very bad day does not distort what counts as normal.

**The agent has a step limit.** The graph stops after 15 steps, which prevents endless loops and limits cost.
