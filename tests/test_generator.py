import csv
import io
import json

from conftest import AS_OF
from teletrust.files import parse_source
from teletrust.generator import generate_batch


def test_same_seed_same_output(cfg):
    assert generate_batch(cfg, "BATCH-001", AS_OF) == generate_batch(cfg, "BATCH-001", AS_OF)


def test_clean_batch_is_consistent_and_test_only(cfg):
    files = generate_batch(cfg, "BATCH-001", AS_OF)
    customers = list(csv.DictReader(io.StringIO(files["customers.csv"])))
    ids = {c["customer_id"] for c in customers}
    subs = [json.loads(line) for line in files["subscriptions.json"].splitlines()]
    assert {s["customer_id"] for s in subs} <= ids
    assert all(c["email"].endswith("@example.test") and c["phone"].startswith("00000") for c in customers)


def test_fault_batch_adds_column(cfg):
    files = generate_batch(cfg, "BATCH-002", AS_OF, inject_faults=True)
    assert files["payments.csv"].splitlines()[0].endswith("payment_mode")
    assert json.loads(files["manifest.json"])["schema_version"] == "1.1"


def test_unparsable_lines_are_kept():
    rows = parse_source("subscriptions", '{"subscription_id": "a"}\n{broken\n', "BATCH-001", "1.0")
    assert [r["parse_status"] for r in rows] == ["OK", "FAILED"]
    assert rows[1]["raw_payload"] == "{broken"
