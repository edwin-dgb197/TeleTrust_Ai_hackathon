"""Publication policy and incident payload. Pure functions."""
from __future__ import annotations

PUBLISHED = "PUBLISHED"
WARNINGS = "PUBLISHED_WITH_WARNINGS"
HELD = "HELD"
APPROVED_PARTIAL = "PUBLISHED_VALID_ONLY_APPROVED"


def publication_status(results: list[dict], approved: bool = False) -> str:
    """Any critical failure holds the batch unless a valid-records-only publish was approved."""
    failed = [r for r in results if r["failed_count"] > 0]
    if any(r["severity"] == "CRITICAL" for r in failed):
        return APPROVED_PARTIAL if approved else HELD
    return WARNINGS if failed else PUBLISHED


def incident_payload(batch_id: str, status: str, counts: dict, results: list[dict],
                     risk_score: float, risk_level: str) -> dict:
    failures: dict[str, int] = {}
    for r in results:
        failures[r["rule_code"]] = failures.get(r["rule_code"], 0) + r["failed_count"]
    return {
        "incident_id": f"INC-{batch_id}",
        "batch_id": batch_id,
        "pipeline_status": status,
        "total_records": counts["read"],
        "valid_records": counts["valid"],
        "quarantined_records": counts["quarantined"],
        "duplicate_count": counts["duplicates"],
        "invalid_amount_count": failures.get("PAYMENT_AMOUNT_FORMAT", 0) + failures.get("PAYMENT_AMOUNT_POSITIVE", 0),
        "late_arrival_count": counts["late"],
        "schema_change_detected": counts["schema_change"],
        "risk_score": risk_score,
        "risk_level": risk_level,
        "rule_failures": failures,
        "affected_datasets": sorted({r["entity_name"] for r in results if r["failed_count"]}),
        "evidence_refs": sorted(r["result_id"] for r in results if r["failed_count"]),
    }
