"""Create synthetic streaming media data, including faults for us to detect later."""
import json
import random
from datetime import date, datetime, time, timedelta

import pandas as pd

from src import config

GENRES = ["Drama", "Comedy", "News", "Sports", "Documentary"]
EVENT_WEIGHTS = [60, 35, 5]  # same order as config.VALID_EVENT_TYPES


def make_catalog(num_titles: int = 50) -> pd.DataFrame:
    """Build the list of titles that customers can watch."""
    rows = []
    for number in range(1, num_titles + 1):
        rows.append({
            "content_id": f"C{number:03d}",
            "title": f"Sample Title {number}",
            "genre": random.choice(GENRES),
        })
    return pd.DataFrame(rows)

def make_events(day: date, content_ids: list[str], count: int) -> pd.DataFrame:
    """Build one clean day of customer events."""
    midnight = datetime.combine(day, time.min)
    rows = []
    for number in range(1, count + 1):
        event_time = midnight + timedelta(seconds=random.randrange(86_400))
        rows.append({
            "event_id": f"{day:%Y%m%d}-{number:05d}",
            "event_type": random.choices(config.VALID_EVENT_TYPES, EVENT_WEIGHTS)[0],
            "event_timestamp": event_time.isoformat(),
            "customer_id": f"U{random.randint(1, 300):04d}",
            "content_id": random.choice(content_ids),
        })
    return pd.DataFrame(rows)

def add_missing_content_ids(events: pd.DataFrame) -> pd.DataFrame:
    """Blank out content_id on 8% of rows."""
    events = events.copy()
    rows = events.sample(frac=0.08, random_state=config.RANDOM_SEED).index
    events.loc[rows, "content_id"] = None
    return events


def add_duplicates(events: pd.DataFrame) -> pd.DataFrame:
    """Send 5% of rows twice, as a retried upload would."""
    repeated = events.sample(frac=0.05, random_state=config.RANDOM_SEED)
    return pd.concat([events, repeated], ignore_index=True)


def add_invalid_types(events: pd.DataFrame) -> pd.DataFrame:
    """Give 4% of rows an event type that is not on our list."""
    events = events.copy()
    rows = events.sample(frac=0.04, random_state=config.RANDOM_SEED).index
    events.loc[rows, "event_type"] = "ad_impresion"
    return events


def rename_customer_column(events: pd.DataFrame) -> pd.DataFrame:
    """Rename a column, as an upstream team might without telling us."""
    return events.rename(columns={"customer_id": "user_id"})


def drop_most_rows(events: pd.DataFrame) -> pd.DataFrame:
    """Keep only the first 30% of the day, as if the feed stopped early."""
    ordered = events.sort_values("event_timestamp")
    return ordered.head(int(len(events) * 0.30))


def drop_ad_impressions(events: pd.DataFrame) -> pd.DataFrame:
    """Lose 80% of ad impressions while everything else looks normal."""
    impressions = events[events["event_type"] == "ad_impression"]
    lost = impressions.sample(frac=0.80, random_state=config.RANDOM_SEED).index
    return events.drop(lost)

# Day number (0 is the first day) -> the fault to add on that day.
FAULTS = {
    5: add_missing_content_ids,
    7: add_duplicates,
    8: add_invalid_types,
    10: rename_customer_column,
    11: drop_most_rows,
    13: drop_ad_impressions,
}


def main() -> None:
    random.seed(config.RANDOM_SEED)
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)

    catalog = make_catalog()
    catalog.to_csv(config.RAW_DIR / "content_catalog.csv", index=False)
    content_ids = catalog["content_id"].tolist()

    answer_key = {}
    for day_number in range(config.NUM_DAYS):
        day = config.START_DATE + timedelta(days=day_number)
        count = random.randint(int(config.EVENTS_PER_DAY * 0.95), int(config.EVENTS_PER_DAY * 1.05))
        events = make_events(day, content_ids, count)

        add_fault = FAULTS.get(day_number)
        if add_fault:
            events = add_fault(events)
            answer_key[day.isoformat()] = add_fault.__name__

        path = config.RAW_DIR / f"events_{day}.csv"
        events.to_csv(path, index=False)
        print(f"{path.name}: {len(events)} rows")

    key_path = config.RAW_DIR.parent / "answer_key.json"
    key_path.write_text(json.dumps(answer_key, indent=2))
    print(f"Added {len(answer_key)} faults. Answer key: {key_path.name}")


if __name__ == "__main__":
    main()
