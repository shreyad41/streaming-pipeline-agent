"""Settings shared by every part of the project."""
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"

START_DATE = date(2026, 12, 1)
NUM_DAYS = 14
EVENTS_PER_DAY = 1000
RANDOM_SEED = 42

VALID_EVENT_TYPES = ["content_view", "ad_impression", "ad_click"]
DB_PATH = PROJECT_ROOT / "data" / "processed" / "streaming.db"
LOG_PATH = PROJECT_ROOT / "logs" / "pipeline.log"

MODEL_NAME = "gpt-6-luna"
