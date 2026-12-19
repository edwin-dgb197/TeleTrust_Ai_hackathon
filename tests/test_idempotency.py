import pytest

from conftest import AS_OF
from teletrust.approvals import ApprovalError, latest, next_event
from teletrust.config import ConfigError, check_batch_id
from teletrust.files import parse_source
from teletrust.generator import generate_batch
from teletrust.pipeline import setup_statements


def test_ingest_keys_are_stable_and_unique(cfg):
    text = generate_batch(cfg, "BATCH-002", AS_OF, inject_faults=True)["payments.csv"]
    first = [r["ingest_key"] for r in parse_source("payments", text, "BATCH-002", "1.1")]
    again = [r["ingest_key"] for r in parse_source("payments", text, "BATCH-002", "1.1")]
    # duplicated source lines stay distinct Bronze events; retries map onto the same keys
    assert first == again and len(set(first)) == len(first)


def test_approval_gate():
    requested = {"approval_id": "A1", "state": "REQUESTED", "actor": "u", "event_seq": 1}
    with pytest.raises(ApprovalError):
        next_event(requested, "EXECUTED", "u")
    approved = next_event(requested, "APPROVED", "v")
    executed = next_event(approved, "EXECUTED", "v")
    assert latest([executed, requested, approved], "A1") == executed
    with pytest.raises(ApprovalError):
        next_event(next_event(requested, "REJECTED", "v"), "EXECUTED", "v")


def test_batch_id_is_validated():
    with pytest.raises(ConfigError):
        check_batch_id("BATCH-001' OR '1'='1")


def test_setup_sql_renders_and_is_repeat_safe(cfg):
    statements = setup_statements(cfg)
    assert len(statements) > 20 and not any("$" in s for s in statements)
    assert all("IF NOT EXISTS" in s for s in statements)
