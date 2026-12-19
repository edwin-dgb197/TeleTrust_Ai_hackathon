"""Pure presentation logic: labels, grouping and filtering. No Streamlit, no I/O."""
from __future__ import annotations

import json

BATCH_STATUS = {
    "PUBLISHED": ("Published", "good"),
    "PUBLISHED_WITH_WARNINGS": ("Published with warnings", "warn"),
    "HELD": ("Held for data quality", "bad"),
    "PUBLISHED_VALID_ONLY_APPROVED": ("Recovered, valid rows only", "info"),
}
INCIDENT_STATUS = {"OPEN": ("Open", "bad"), "RECOVERED_TEST_MODE": ("Recovered (test mode)", "good")}
SEVERITY_TONE = {"CRITICAL": "bad", "HIGH": "bad", "ERROR": "warn", "MEDIUM": "warn", "WARNING": "warn",
                 "LOW": "good"}
APPROVAL_TONE = {"REQUESTED": "warn", "APPROVED": "info", "REJECTED": "bad", "EXECUTED": "good",
                 "NOT_REQUESTED": "muted"}
ACTION = {"REQUESTED": "Request", "APPROVED": "Approve", "REJECTED": "Reject", "EXECUTED": "Execute"}
STAGES = ["ingest_bronze", "validate_and_mask_silver", "publish_gold", "score_and_summarize"]


def num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def flag(value) -> bool:
    return str(value).lower() == "true"


def label(mapping: dict, value: str) -> tuple[str, str]:
    return mapping.get(value, (str(value or "Unknown").replace("_", " ").capitalize(), "muted"))


def when(value) -> str:
    """'2026-01-15T12:30:05.123Z' -> '2026-01-15 12:30' (UTC)."""
    return str(value)[:16].replace("T", " ") if value else ""


def humanize(code: str) -> str:
    return (code or "").replace("_", " ").capitalize()


def payload(incident: dict) -> dict:
    return json.loads(incident.get("payload_json") or "{}")


def primary_rule(incident: dict) -> str:
    """The most frequent blocking rule; warnings only if nothing else failed."""
    failures = payload(incident).get("rule_failures", {})
    warnings = ("PAYMENT_ARRIVED_LATE", "SCHEMA_NEW_COLUMN")
    blocking = {k: v for k, v in failures.items() if k not in warnings and not k.startswith("DUPLICATE_") and v}
    pool = blocking or failures
    return max(pool, key=lambda k: (pool[k], k)) if pool else ""


def filter_incidents(incidents: list[dict], search: str = "", statuses=(), severities=(), batches=(),
                     rules=(), since: str = "", until: str = "") -> list[dict]:
    needle = search.strip().lower()

    def keep(i: dict) -> bool:
        codes = set(payload(i).get("rule_failures", {}))
        text = " ".join([i["incident_id"], i["batch_id"], i["status"], *codes]).lower()
        day = str(i.get("opened_at") or "")[:10]
        return ((not needle or needle in text)
                and (not statuses or i["status"] in statuses)
                and (not severities or i["severity"] in severities)
                and (not batches or i["batch_id"] in batches)
                and (not rules or bool(codes & set(rules)))
                and (not since or day >= since) and (not until or day <= until))

    return sorted((i for i in incidents if keep(i)), key=lambda i: str(i.get("opened_at")), reverse=True)


def rule_field(code: str) -> str:
    """The source field a rule refers to. Values themselves are never shown."""
    if code.startswith("PAYMENT_AMOUNT"):
        return "amount"
    if code.startswith("SUBSCRIPTION_AMOUNT"):
        return "monthly_amount"
    if code == "PAYMENT_ARRIVED_LATE":
        return "payment_timestamp"
    if code.endswith("REFERENCE_EXISTS"):
        return "customer_id" if code.startswith("CUSTOMER") else "subscription_id"
    if code.startswith("DUPLICATE_"):
        return code.removeprefix("DUPLICATE_").lower() + "_id"
    for suffix in ("_REQUIRED", "_FORMAT", "_ACCEPTED"):
        if code.endswith(suffix):
            return code.removesuffix(suffix).lower()
    return "row structure"


def requests(events: list[dict]) -> list[dict]:
    """One row per recovery request, newest first, folded from the append-only events."""
    grouped: dict[str, list[dict]] = {}
    for event in events:
        grouped.setdefault(event["approval_id"], []).append(event)
    rows = []
    for approval_id, items in grouped.items():
        items.sort(key=lambda e: int(num(e["event_seq"])))
        first, last = items[0], items[-1]
        decision = next((e for e in items if e["state"] in ("APPROVED", "REJECTED")), {})
        runs = [e for e in items if e["state"] == "EXECUTED"]
        rows.append({
            "approval_id": approval_id, "batch_id": first["batch_id"], "incident_id": first["incident_id"],
            "action": first["requested_action"], "state": last["state"],
            "requested_by": first["actor"], "requested_at": first["event_at"], "reason": first.get("reason") or "",
            "decided_by": decision.get("actor", ""), "decided_at": decision.get("event_at", ""),
            "decision_note": decision.get("reason") or "",
            "executions": len(runs), "result": json.loads(runs[-1]["execution_result"] or "{}") if runs else {},
        })
    return sorted(rows, key=lambda r: str(r["requested_at"]), reverse=True)


def run_label(row: dict) -> tuple[str, str]:
    status, category = row["status"], row.get("error_category") or ""
    if status == "FAILED":
        kind = {"DEPENDENCY_ERROR": "dependency", "TECHNICAL_TRANSIENT": "technical",
                "SCHEMA_ERROR": "schema", "SOURCE_DATA_ERROR": "source data"}.get(category, "unclassified")
        return f"Failed: {kind}", "bad"
    if status == "HELD":
        return "Held for data quality", "warn"
    return ("Succeeded after retry", "good") if num(row.get("attempt")) > 1 else ("Succeeded", "good")


def job_runs(rows: list[dict]) -> list[dict]:
    """Group stage attempts into job runs. A run without an ingest stage is a recovery execution."""
    grouped: dict[tuple, list[dict]] = {}
    for row in rows:
        grouped.setdefault((row["batch_id"], row["run_id"]), []).append(row)
    out = []
    for (batch_id, run_id), stages in grouped.items():
        stages.sort(key=lambda s: str(s["started_at"]))
        final = {s["stage"]: s for s in stages}  # last attempt of each stage wins
        states = [run_label(s) for s in final.values()]
        failed = next((s for s in states if s[1] == "bad"), None)
        held = next((s for s in states if s[1] == "warn"), None)
        recovery = "ingest_bronze" not in final
        outcome = failed or held or (("Recovery: valid rows published", "info") if recovery else ("Succeeded", "good"))
        out.append({
            "batch_id": batch_id, "run_id": run_id, "kind": "Recovery" if recovery else "Pipeline",
            "outcome": outcome[0], "tone": outcome[1], "started_at": stages[0]["started_at"],
            "ended_at": stages[-1]["ended_at"], "attempts": len(stages),
            "retried": any(num(s.get("attempt")) > 1 for s in stages) or len(stages) > len(final),
            "duration_seconds": sum(num(s["duration_seconds"]) for s in stages), "stages": stages,
        })
    return sorted(out, key=lambda r: str(r["started_at"]), reverse=True)


def audit_rows(events: list[dict], runs: list[dict]) -> list[dict]:
    """Recovery decisions plus automatic retries, newest first."""
    rows = [{"timestamp": e["event_at"], "actor": e["actor"], "batch_id": e["batch_id"],
             "incident_id": e["incident_id"], "action": ACTION.get(e["state"], e["state"]),
             "outcome": e["state"], "reason": e.get("reason") or "", "correlation_id": e["approval_id"]}
            for e in events]
    rows += [{"timestamp": r["started_at"], "actor": "pipeline", "batch_id": r["batch_id"], "incident_id": "",
              "action": "Retry", "outcome": r["status"], "reason": f"{r['stage']}, attempt {int(num(r['attempt']))}",
              "correlation_id": r["run_id"]} for r in runs if num(r.get("attempt")) > 1]
    return sorted(rows, key=lambda r: str(r["timestamp"]), reverse=True)
