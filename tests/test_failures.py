import pytest

from teletrust import failures as f
from teletrust.approvals import ApprovalError, authorize, next_event, open_request


@pytest.mark.parametrize("exc,category", [
    (ConnectionError("reset"), f.TECHNICAL_TRANSIENT),
    (RuntimeError("HTTP 503 temporarily unavailable"), f.TECHNICAL_TRANSIENT),
    (f.DependencyError("x"), f.DEPENDENCY_ERROR),
    (FileNotFoundError("manifest.json"), f.DEPENDENCY_ERROR),
    (f.SourceDataError("checksum mismatch"), f.SOURCE_DATA_ERROR),
    (RuntimeError("[DELTA_SCHEMA_MISMATCH]"), f.SCHEMA_ERROR),
    (KeyError("boom"), f.UNKNOWN_ERROR),
])
def test_classification(exc, category):
    assert f.classify(exc) == category


def _failing(exc, times):
    calls = []

    def call(attempt):
        calls.append(attempt)
        if attempt <= times:
            raise exc
        return "ok"
    return call, calls


def test_only_transient_is_retried_and_bounded():
    call, calls = _failing(ConnectionError(), 1)
    assert f.with_retry(call, sleep=lambda s: None) == "ok" and calls == [1, 2]
    call, calls = _failing(ConnectionError(), 99)
    with pytest.raises(ConnectionError):
        f.with_retry(call, sleep=lambda s: None)
    assert calls == [1, 2, 3]
    call, calls = _failing(f.SourceDataError("bad"), 99)
    with pytest.raises(f.SourceDataError):
        f.with_retry(call, sleep=lambda s: None)
    assert calls == [1]


def test_hold_category():
    row = {"severity": "CRITICAL", "failed_count": 1}
    assert f.hold_category([{**row, "rule_code": "PAYMENT_AMOUNT_FORMAT"}]) == f.SOURCE_DATA_ERROR
    assert f.hold_category([{**row, "rule_code": "SCHEMA_UNKNOWN_COLUMN"}]) == f.SCHEMA_ERROR
    assert f.hold_category([]) is None


def test_rejected_request_cannot_execute_and_closes():
    requested = {"approval_id": "A1", "state": "REQUESTED", "actor": "u", "event_seq": 1}
    rejected = next_event(requested, "REJECTED", "u")
    assert open_request([requested]) == "A1" and open_request([requested, rejected]) is None
    with pytest.raises(ApprovalError):
        next_event(rejected, "EXECUTED", "u")


def test_unlisted_actor_is_refused():
    authorize("A@x.test", ("a@x.test",))
    with pytest.raises(ApprovalError):
        authorize("b@x.test", ("a@x.test",))
