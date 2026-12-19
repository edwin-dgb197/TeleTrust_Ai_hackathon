"""Batch counts derived from collected Silver outputs (lists of dicts)."""
from __future__ import annotations


def batch_counts(rows: dict[str, list[dict]]) -> dict:
    valid = sum(len(rows[e]) for e in ("customers", "subscriptions", "payments"))
    quarantine = rows["quarantine"]
    bad_payments = sum(q["entity_name"] == "payments" for q in quarantine)
    return {
        "read": valid + len(quarantine),
        "valid": valid,
        "quarantined": len(quarantine),
        "duplicates": sum(any(c.startswith("DUPLICATE_") for c in q["reason_codes"]) for q in quarantine),
        "missing_required": sum(any(c.endswith("_REQUIRED") for c in q["reason_codes"]) for q in quarantine),
        "late": sum(r["failed_count"] for r in rows["quality_results"] if r["rule_code"] == "PAYMENT_ARRIVED_LATE"),
        "payments_read": len(rows["payments"]) + bad_payments,
        "payments_valid": len(rows["payments"]),
        "failed_payments": sum(p["payment_status"] == "FAILED" for p in rows["payments"]),
        "schema_change": any(r["rule_code"].startswith("SCHEMA_") and r["failed_count"]
                             for r in rows["quality_results"]),
    }
