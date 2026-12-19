import pytest

from conftest import AS_OF, KEY
from teletrust import anomaly, gold
from teletrust.generator import generate_batch
from teletrust.pipeline_metrics import batch_counts
from teletrust.silver import transform


def run(files, make_bronze, cfg, prior=None):
    out = transform(make_bronze(files), prior or {}, cfg, KEY)
    collected = {name: [r.asDict() for r in df.collect()] for name, df in out.items()}
    return out, collected


def failures(rows):
    return {r["rule_code"]: r["failed_count"] for r in rows["quality_results"]}


@pytest.fixture(scope="module")
def clean(cfg, make_bronze):
    return run(generate_batch(cfg, "BATCH-001", AS_OF), make_bronze, cfg)


@pytest.fixture(scope="module")
def faulty(cfg, make_bronze, clean):
    return run(generate_batch(cfg, "BATCH-002", AS_OF, inject_faults=True), make_bronze, cfg, clean[0])


def test_clean_batch_publishes(clean):
    _, rows = clean
    assert rows["quarantine"] == [] and rows["quality_results"] == []
    assert (len(rows["customers"]), len(rows["subscriptions"]), len(rows["payments"])) == (40, 40, 80)
    assert gold.publication_status(rows["quality_results"]) == gold.PUBLISHED


def test_masked_ids_join_and_no_source_ids(clean):
    _, rows = clean
    ids = {c["test_customer_id"] for c in rows["customers"]}
    assert {p["test_customer_id"] for p in rows["payments"]} <= ids
    assert "SRC-" not in str(rows["customers"] + rows["subscriptions"] + rows["payments"])


def test_injected_faults_detected(faulty):
    _, rows = faulty
    assert failures(rows) == {
        "CUSTOMER_NAME_REQUIRED": 1, "PAYMENT_AMOUNT_FORMAT": 6, "PAYMENT_AMOUNT_POSITIVE": 1,
        "CUSTOMER_ID_REQUIRED": 1, "CUSTOMER_REFERENCE_EXISTS": 3, "PAYMENT_ARRIVED_LATE": 6,
        "DUPLICATE_TRANSACTION": 10, "SCHEMA_NEW_COLUMN": 50,
    }
    # late rows stay valid; 21 bad payments + 1 nameless customer are quarantined
    assert len(rows["quarantine"]) == 22 and len(rows["payments"]) == 29
    assert gold.publication_status(rows["quality_results"]) == gold.HELD
    assert gold.publication_status(rows["quality_results"], approved=True) == gold.APPROVED_PARTIAL


def test_fault_batch_scores_higher(cfg, clean, faulty):
    scores = []
    for _, rows in (clean, faulty):
        counts = batch_counts(rows)
        assert counts["read"] == counts["valid"] + counts["quarantined"]
        scores.append(anomaly.score(anomaly.features(counts)))
    assert scores[0][1] == "LOW" and scores[1][1] == "MEDIUM" and scores[1][0] > scores[0][0]


def test_replayed_batch_is_all_duplicates(cfg, make_bronze, clean):
    """Same business keys arriving again in a later batch must not be accepted twice."""
    files = generate_batch(cfg, "BATCH-001", AS_OF)
    _, rows = run(files, make_bronze, cfg, clean[0])
    assert rows["customers"] == rows["subscriptions"] == rows["payments"] == []
    assert len(rows["quarantine"]) == 160
