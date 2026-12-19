"""Transparent weighted risk score. A prioritisation aid, not a trained model or fraud probability."""
from __future__ import annotations

DEFAULT_WEIGHTS = {
    "invalid_row_rate": 25,
    "duplicate_row_rate": 20,
    "late_arrival_rate": 15,
    "missing_field_rate": 10,
    "payment_failure_rate": 10,
    "schema_change_indicator": 10,
    "reconciliation_difference_rate": 10,
}


def _rate(part: int, whole: int) -> float:
    return min(max(part / whole, 0.0), 1.0) if whole else 0.0


def features(c: dict) -> dict:
    """c holds batch counts; see pipeline.batch_counts."""
    return {
        "invalid_row_rate": _rate(c["quarantined"], c["read"]),
        "duplicate_row_rate": _rate(c["duplicates"], c["read"]),
        "late_arrival_rate": _rate(c["late"], c["payments_read"]),
        "missing_field_rate": _rate(c["missing_required"], c["read"]),
        "payment_failure_rate": _rate(c["failed_payments"], c["payments_valid"]),
        "schema_change_indicator": 1.0 if c["schema_change"] else 0.0,
        "reconciliation_difference_rate": _rate(abs(c["read"] - c["valid"] - c["quarantined"]), c["read"]),
    }


def score(values: dict, weights: dict | None = None, low_max: int = 19, medium_max: int = 49) -> tuple[float, str]:
    weights = weights or DEFAULT_WEIGHTS
    total = sum(weights.get(name, 0) * value for name, value in values.items())
    total = round(min(max(total, 0.0), 100.0), 2)
    # Bands are whole numbers (0-19, 20-49, 50+), so band the floor of the score.
    level = "LOW" if int(total) <= low_max else "MEDIUM" if int(total) <= medium_max else "HIGH"
    return total, level
