import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))

from teletrust.config import load_config  # noqa: E402
from teletrust.files import SOURCES, parse_source  # noqa: E402

AS_OF = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
KEY = b"unit-test-key-not-a-secret-0000"
BRONZE = ("batch_id string, source_file string, source_format string, source_system string, line_number long, "
          "schema_version string, raw_payload string, fields_json string, record_hash string, ingest_key string, "
          "parse_status string, parse_error string, event_timestamp string, ingestion_timestamp timestamp")


@pytest.fixture(scope="session")
def cfg():
    return load_config(ROOT / "config", catalog="unit", customers=40, subscriptions=40, payments=80, ai_endpoint="")


@pytest.fixture(scope="session")
def spark():
    from pyspark.sql import SparkSession

    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    session = (SparkSession.builder.master("local[2]").appName("teletrust-tests")
               .config("spark.ui.enabled", "false")
               .config("spark.sql.shuffle.partitions", "2")
               .config("spark.sql.session.timeZone", "UTC")
               .config("spark.sql.ansi.enabled", "true")  # as on serverless
               .config("spark.sql.execution.arrow.pyspark.enabled", "true")
               .config("spark.sql.execution.arrow.pyspark.fallback.enabled", "false")
               .getOrCreate())
    yield session
    session.stop()


@pytest.fixture(scope="session")
def make_bronze(spark):
    def _make(files: dict[str, str]) -> dict:
        manifest = json.loads(files["manifest.json"])
        frames = {}
        for entity, (name, _, _) in SOURCES.items():
            rows = parse_source(entity, files[name], manifest["batch_id"], manifest["schema_version"])
            pdf = pd.DataFrame(rows).assign(ingestion_timestamp=AS_OF)
            frames[entity] = spark.createDataFrame(pdf[[c.split()[0] for c in BRONZE.split(", ")]], BRONZE)
        return frames

    return _make
