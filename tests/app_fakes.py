"""Made-up rows shaped like the app's views. Test input only; never shown to users."""
import json


def data(status="HELD", approval_state=""):
    names = ["batches", "incidents", "violations", "risk", "evidence", "approvals", "runs"]
    if status == "EMPTY":
        return {n: [] for n in names}
    batch = {"batch_id": "BATCH-004", "status": status, "source_records": "71", "records_read": "71",
             "records_valid": "49", "records_quarantined": "22", "records_published": "0", "rule_violations": "78",
             "unique_affected": "28", "reconciled": "true", "risk_score": "22.65", "risk_level": "MEDIUM",
             "updated_at": "2026-01-15T12:00:00Z"}
    failures = {"PAYMENT_AMOUNT_FORMAT": 6, "DUPLICATE_TRANSACTION": 10}
    incident = {"incident_id": "INC-BATCH-004", "batch_id": "BATCH-004", "status": "OPEN", "severity": "MEDIUM",
                "opened_at": "2026-01-15T12:00:00Z", "summary_type": "TEMPLATE_FALLBACK", "summary_json": "{}",
                "payload_json": json.dumps({"rule_failures": failures, "quarantined_records": 22})}
    violation = {"batch_id": "BATCH-004", "entity_name": "payments", "rule_code": "PAYMENT_AMOUNT_FORMAT",
                 "severity": "CRITICAL", "dimension": "Validity", "violations": "6", "total_count": "50"}
    evidence = {"batch_id": "BATCH-004", "entity_name": "payments", "masked_record_id": "TT-abc",
                "reason_codes": "PAYMENT_AMOUNT_FORMAT", "source_file": "BATCH-004/payments.csv", "line_number": "2"}
    run = {"batch_id": "BATCH-004", "run_id": "1", "stage": "ingest_bronze", "attempt": "1", "status": "FAILED",
           "error_category": "TECHNICAL_TRANSIENT", "error_message": "reset", "duration_seconds": "3",
           "started_at": "2026-01-15T12:00:00Z", "ended_at": "2026-01-15T12:00:03Z"}
    runs = [run, {**run, "attempt": "2", "status": "SUCCESS", "error_category": "", "error_message": None},
            {**run, "stage": "publish_gold", "status": "HELD", "error_category": "SOURCE_DATA_ERROR",
             "error_message": None, "started_at": "2026-01-15T12:01:00Z"}]
    approvals = []
    if approval_state:
        base = {"approval_id": "APR-1", "batch_id": "BATCH-004", "incident_id": "INC-BATCH-004",
                "requested_action": "PUBLISH_VALID_RECORDS", "actor": "u", "reason": "r",
                "execution_result": None}
        approvals = [{**base, "event_seq": "1", "state": "REQUESTED", "event_at": "1",
                      "is_latest": str(approval_state == "REQUESTED").lower()}]
        if approval_state != "REQUESTED":
            approvals.append({**base, "event_seq": "2", "state": approval_state, "event_at": "2",
                              "is_latest": "true"})
    return {"batches": [batch], "incidents": [incident], "violations": [violation], "risk": [],
            "evidence": [evidence], "approvals": approvals, "runs": runs}
