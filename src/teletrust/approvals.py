"""Approval-gated, test-mode recovery as an append-only event log."""
from __future__ import annotations

ACTION = "PUBLISH_VALID_RECORDS"


class ApprovalError(RuntimeError):
    pass


def latest(events: list[dict], approval_id: str) -> dict:
    matching = [e for e in events if e["approval_id"] == approval_id]
    if not matching:
        raise ApprovalError(f"unknown approval_id {approval_id}")
    return max(matching, key=lambda e: e["event_seq"])


def next_event(current: dict, step: str, actor: str) -> dict:
    """Allowed: REQUESTED -> APPROVED|REJECTED; APPROVED -> EXECUTED (repeatable and idempotent)."""
    allowed = {"REQUESTED": {"APPROVED", "REJECTED"}, "APPROVED": {"EXECUTED"}, "EXECUTED": {"EXECUTED"}}
    if step not in allowed.get(current["state"], set()):
        raise ApprovalError(f"cannot go from {current['state']} to {step}")
    return {**current, "state": step, "actor": actor, "event_seq": current["event_seq"] + 1}


def open_request(events: list[dict]) -> str | None:
    """approval_id of a request still awaiting decision or execution."""
    for approval_id in sorted({e["approval_id"] for e in events}):
        if latest(events, approval_id)["state"] in ("REQUESTED", "APPROVED"):
            return approval_id
    return None


def authorize(actor: str, approvers: tuple[str, ...]) -> None:
    """approvers is empty only in interactive use, where workspace permissions are the control."""
    if approvers and actor.lower() not in {a.lower() for a in approvers}:
        raise ApprovalError(f"{actor} is not an authorised approver")
