import pytest

from teletrust import anomaly, summarizer


def test_score_bands_and_clamp():
    zero = dict.fromkeys(anomaly.DEFAULT_WEIGHTS, 0.0)
    assert anomaly.score(zero) == (0.0, "LOW")
    assert anomaly.score(dict.fromkeys(zero, 1.0)) == (100.0, "HIGH")
    assert anomaly.score({**zero, "duplicate_row_rate": 1.0}) == (20.0, "MEDIUM")
    assert anomaly.score({**zero, "invalid_row_rate": 1.0}, {"invalid_row_rate": 500}) == (100.0, "HIGH")


PAYLOAD = {
    "incident_id": "INC-BATCH-002", "batch_id": "BATCH-002", "pipeline_status": "HELD",
    "total_records": 100, "valid_records": 82, "quarantined_records": 18, "duplicate_count": 5,
    "invalid_amount_count": 8, "late_arrival_count": 3, "schema_change_detected": True,
    "risk_score": 72.0, "risk_level": "HIGH", "rule_failures": {"DUPLICATE_TRANSACTION": 5},
    "affected_datasets": ["payments"], "evidence_refs": ["QR-BATCH-002-payments-DUPLICATE_TRANSACTION"],
}


def test_template_cites_only_supplied_facts():
    summary, label, _ = summarizer.summarize(PAYLOAD)
    assert label == "template_fallback"
    assert PAYLOAD["evidence_refs"][0] in summary["evidence"]
    assert summarizer._numbers(" ".join(summary.values())) <= summarizer._numbers(str(PAYLOAD))


@pytest.mark.parametrize("reply", ["not json", '{"what_happened": "x"}'])
def test_bad_model_output_falls_back(reply):
    _, label, reason = summarizer.summarize(PAYLOAD, "some-endpoint", call=lambda *_: reply)
    assert label == "template_fallback" and reason


def test_invented_number_is_rejected():
    import json
    reply = json.dumps(dict.fromkeys(summarizer.KEYS, "9999 records lost"))
    _, label, reason = summarizer.summarize(PAYLOAD, "some-endpoint", call=lambda *_: reply)
    assert label == "template_fallback" and "9999" in reason


def test_timeout_falls_back_and_claims_are_rejected():
    import json

    def boom(*_):
        raise TimeoutError("endpoint timed out")
    _, label, reason = summarizer.summarize(PAYLOAD, "e", call=boom)
    assert label == "template_fallback" and "TimeoutError" in reason
    for text in ("The data has been fixed.", "Contact someone@example.test", "See SRC-C001"):
        reply = json.dumps(dict.fromkeys(summarizer.KEYS, text))
        assert summarizer.summarize(PAYLOAD, "e", call=lambda *_: reply)[1] == "template_fallback"
    assert not {"phone", "email", "customer_name", "raw_payload"} & set(PAYLOAD)
