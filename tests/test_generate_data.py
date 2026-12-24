import random
from datetime import date

from src import config
from src import generate_data as gen


def sample_day():
    random.seed(1)
    return gen.make_events(date(2026, 12, 1), ["C001", "C002"], count=200)


def test_clean_day_has_no_problems():
    events = sample_day()
    assert len(events) == 200
    assert events["event_id"].is_unique
    assert events.notna().all().all()
    assert events["event_type"].isin(config.VALID_EVENT_TYPES).all()


def test_missing_ids_fault_blanks_eight_percent():
    events = gen.add_missing_content_ids(sample_day())
    assert events["content_id"].isna().sum() == 16


def test_duplicates_fault_repeats_event_ids():
    events = gen.add_duplicates(sample_day())
    assert events["event_id"].duplicated().sum() == 10
