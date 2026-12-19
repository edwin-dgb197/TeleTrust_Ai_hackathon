"""Incident queue and detail, recovery workflow, and the read-only audit trail."""
from __future__ import annotations

import json

import altair as alt
import pandas as pd
import streamlit as st

import components as ui
import model as m
from backend import open_approval

STEPS = ["Review evidence", "Request", "Decision", "Execute", "Result"]


def recovery_panel(ctx, batch_id: str, key: str) -> None:
    """Offers only what the current backend state allows. The recovery job re-checks everything."""
    batch = next((b for b in ctx.batches if b["batch_id"] == batch_id), None)
    if batch is None:
        st.info("No batch record for this incident.")
        return
    events = [e for e in ctx.approvals if e["batch_id"] == batch_id]
    pending = open_approval(events)
    history = m.requests(events)
    executed = next((r for r in history if r["state"] == "EXECUTED"), None)
    step = (3 if pending["state"] == "APPROVED" else 2) if pending else (4 if executed else 1)
    ui.steps(STEPS, step)
    ui.section("Scope", f"Publish only the valid records of {batch_id} in test mode. "
                        f"{int(m.num(batch['records_quarantined']))} quarantined records stay unpublished. "
                        "Source files and raw evidence are not modified.")
    if executed and not pending:
        result = executed["result"]
        ui.kpis([("Outcome", m.label(m.BATCH_STATUS, result.get("status"))[0], "", result.get("status", "")),
                 ("Published", result.get("published", "n/a"), "eligible records", ""),
                 ("Still quarantined", int(m.num(batch["records_quarantined"])), "records", ""),
                 ("Audit reference", executed["approval_id"], f"executed {executed['executions']} time(s)", "")])
        return
    if not ctx.actor:
        st.warning("No authenticated user, so actions are disabled.")
        return
    busy = bool(st.session_state.get("pending_action"))
    if pending is None:
        if batch["status"] != "HELD":
            st.info("This batch is not held, so there is nothing to recover.")
            return
        if history and history[0]["state"] == "REJECTED":
            st.info(f"Previous request {history[0]['approval_id']} was rejected: {history[0]['decision_note']}")
        reason = st.text_input("Reason for the request", key=f"{key}-reason")
        ok = st.checkbox(f"I have reviewed the evidence for {batch_id}", key=f"{key}-seen")
        st.button("Request recovery", type="primary", key=f"{key}-request", disabled=busy or not ok or not reason.strip(),
                  on_click=ctx.queue, args=("request",), kwargs={"batch_id": batch_id, "reason": reason})
        return
    target = {"batch_id": batch_id, "approval_id": pending["approval_id"]}
    st.write(f"Request `{pending['approval_id']}` is **{pending['state']}**.")
    if pending["state"] == "REQUESTED":
        note = st.text_input("Decision note (required to reject)", key=f"{key}-note")
        ok = st.checkbox(f"I am deciding on the scope above for {batch_id}", key=f"{key}-decide")
        left, right = st.columns(2)
        left.button("Approve", type="primary", key=f"{key}-approve", disabled=busy or not ok, on_click=ctx.queue,
                    args=("approve",), kwargs={**target, "reason": note})
        right.button("Reject", key=f"{key}-reject", disabled=busy or not note.strip(), on_click=ctx.queue,
                     args=("reject",), kwargs={**target, "reason": note})
    else:
        ok = st.checkbox(f"I confirm: publish valid records of {batch_id} only", key=f"{key}-confirm")
        st.button("Execute recovery", type="primary", key=f"{key}-execute", disabled=busy or not ok,
                  on_click=ctx.queue, args=("execute",), kwargs=target)


def _detail(ctx, incident: dict) -> None:
    data, batch_id = m.payload(incident), incident["batch_id"]
    summary = json.loads(incident.get("summary_json") or "{}")
    status, tone = m.label(m.INCIDENT_STATUS, incident["status"])
    st.subheader(f"{incident['incident_id']}: {m.humanize(m.primary_rule(incident))}")
    ui.html(ui.badge(status, tone)
            + ui.badge(f"{incident['severity']} severity", m.SEVERITY_TONE.get(incident["severity"], "muted"))
            + ui.badge(incident["summary_type"], "info"))
    ui.kpis([("Batch", batch_id, "", ""),
             ("Risk score", f"{m.num(data.get('risk_score')):.2f}", "", "0-100 heuristic"),
             ("Quarantined", f"{data.get('quarantined_records', 0)} of {data.get('total_records', 0)}", "records", ""),
             ("Opened (UTC)", m.when(incident["opened_at"]), "", "")])
    what, rules, history, sample, evidence, recovery = st.tabs(
        ["Summary", "Rule results", "Execution history", "Affected records", "Evidence", "Recovery"])
    with what:
        ui.section("Summary", summary.get("what_happened", "No summary recorded."))
        ui.section("Measured impact", f"{data.get('total_records', 0)} records read, "
                                      f"{data.get('valid_records', 0)} valid, "
                                      f"{data.get('quarantined_records', 0)} quarantined. "
                                      f"Datasets: {', '.join(data.get('affected_datasets', [])) or 'none'}.")
        ui.section("Likely category", summary.get("likely_category", "Not determined."))
        ui.section("Recommended next action", f"{summary.get('next_checks', '')} {summary.get('remediation', '')}")
        ui.section("Uncertainty", summary.get("uncertainty", ""))
    with rules:
        ui.table([v for v in ctx.violations if v["batch_id"] == batch_id],
                 {"rule_code": "Rule", "severity": "Severity", "entity_name": "Dataset", "violations": "Violations",
                  "total_count": "Rows checked"}, "No rule results.")
        st.caption("Violations can overlap: one record may break several rules.")
    with history:
        stages = [r for r in ctx.runs if r["batch_id"] == batch_id]
        if stages:
            frame = pd.DataFrame([{"time": str(r["started_at"]), "stage": r["stage"], "result": m.run_label(r)[0],
                                   "tone": m.run_label(r)[1], "seconds": m.num(r["duration_seconds"])}
                                  for r in stages])
            names = sorted(set(frame["result"]))
            colors = [ui.COLORS[frame[frame["result"] == n]["tone"].iloc[0]] for n in names]
            ui.chart(alt.Chart(frame).mark_point(filled=True, size=100).encode(
                x=alt.X("time:T", title="Started (UTC)", scale=alt.Scale(type="utc")), y=alt.Y("stage:N", title=None, sort=m.STAGES,
                                                                  axis=alt.Axis(labelLimit=200)),
                color=alt.Color("result:N", scale=alt.Scale(domain=names, range=colors)), shape="result:N",
                tooltip=["stage", "result", "seconds", alt.Tooltip("time:T", title="started")]))
        ui.table([{**j, "start": m.when(j["started_at"])} for j in m.job_runs(stages)],
                 {"start": "Started (UTC)", "kind": "Type", "outcome": "Outcome", "attempts": "Attempts",
                  "run_id": "Run ID"}, "No runs recorded.")
    with sample:
        rows = [{**e, "fields": ", ".join(sorted({m.rule_field(c.strip()) for c in e["reason_codes"].split(",")}))}
                for e in ctx.evidence if e["batch_id"] == batch_id]
        ui.table(ui.paginate(rows, 10, f"sample-{batch_id}"),
                 {"masked_record_id": "Masked record", "reason_codes": "Reason codes", "fields": "Field(s)",
                  "source_file": "Source file", "line_number": "Line"}, "Nothing quarantined.")
        st.caption("Field values are withheld: raw rows are restricted. A blank record ID means the key was missing.")
    with evidence:
        with st.expander("Evidence IDs", expanded=True):
            for ref in data.get("evidence_refs", []):
                st.code(ref, language=None)
        with st.expander("Reconciliation"):
            ui.table([b for b in ctx.batches if b["batch_id"] == batch_id],
                     {"source_records": "Source", "records_valid": "Valid", "records_quarantined": "Quarantined",
                      "records_published": "Published", "reconciled": "Reconciled"}, "No batch record.")
        with st.expander("Source files"):
            files = sorted({e["source_file"] for e in ctx.evidence if e["batch_id"] == batch_id})
            st.write(files or "No quarantined rows.")
        with st.expander("Risk score components"):
            ui.table([r for r in ctx.risk if r["batch_id"] == batch_id],
                     {"feature": "Feature", "value": "Rate", "weight": "Weight", "contribution": "Points"},
                     "No score recorded.")
    with recovery:
        recovery_panel(ctx, batch_id, f"inc-{batch_id}")


def incidents(ctx) -> None:
    everything = ctx.incidents
    states = sorted({i["status"] for i in everything})
    ui.kpis([("Incidents", len(everything), "all states", "")] +
            [(m.label(m.INCIDENT_STATUS, s)[0], sum(i["status"] == s for i in everything), "incidents", s)
             for s in states])
    queue, detail = st.columns([2, 3], gap="medium")
    with queue:
        search = st.text_input("Search", placeholder="Incident, batch, rule or status", key="inc_search")
        with st.expander("Filters"):
            statuses = st.multiselect("Status", states, key="inc_status")
            severities = st.multiselect("Severity", sorted({i["severity"] for i in everything}), key="inc_severity")
            batches = st.multiselect("Batch", sorted({i["batch_id"] for i in everything}), key="inc_batches")
            codes = st.multiselect("Rule", sorted({c for i in everything for c in m.payload(i).get("rule_failures", {})}),
                                   key="inc_rules")
            dates = st.date_input("Opened between", value=(), key="inc_dates")
        since, until = (str(dates[0]), str(dates[-1])) if dates else ("", "")
        if ctx.batch != "All batches":
            batches = [ctx.batch]
        found = m.filter_incidents(everything, search, statuses, severities, batches, codes, since, until)
        st.caption(f"{len(found)} of {len(everything)} incidents")
        if not found:
            st.info("No incidents match. Clean batches do not open one.")
        selected = st.session_state.get("incident_id")
        if found and selected not in {i["incident_id"] for i in found}:
            selected = found[0]["incident_id"]
        for incident in ui.paginate(found, 6, "inc_page"):
            status, tone = m.label(m.INCIDENT_STATUS, incident["status"])
            with st.container(border=True):
                chosen = incident["incident_id"] == selected
                st.button(f"{incident['incident_id']}", key=f"pick-{incident['incident_id']}",
                          type="primary" if chosen else "secondary", on_click=ctx.select_incident,
                          args=(incident["incident_id"],), width="stretch")
                ui.html(ui.badge(incident["severity"], m.SEVERITY_TONE.get(incident["severity"], "muted"))
                        + ui.badge(status, tone)
                        + f"<div class='tt-sub' style='margin:4px 0 0'>{m.humanize(m.primary_rule(incident))}<br>"
                          f"{incident['batch_id']} · {m.payload(incident).get('quarantined_records', 0)} quarantined "
                          f"records · {m.when(incident['opened_at'])}</div>")
    with detail:
        current = next((i for i in found if i["incident_id"] == selected), None)
        if current:
            _detail(ctx, current)
        else:
            st.info("Select an incident to see its details.")


def recovery(ctx) -> None:
    history = m.requests(ctx.approvals)
    if ctx.batch != "All batches":
        history = [r for r in history if r["batch_id"] == ctx.batch]
    st.subheader("Recovery requests")
    ui.table([{**r, "asked": m.when(r["requested_at"]), "decided": m.when(r["decided_at"]),
               "outcome": m.label(m.BATCH_STATUS, r["result"].get("status"))[0] if r["result"] else ""}
              for r in history],
             {"approval_id": "Request", "batch_id": "Batch", "incident_id": "Incident", "state": "Status",
              "action": "Requested action", "requested_by": "Requested by", "asked": "Requested (UTC)",
              "reason": "Reason", "decided_by": "Decided by", "decided": "Decided (UTC)",
              "decision_note": "Decision note", "outcome": "Execution outcome"}, "No recovery requests yet.")
    st.subheader("Act on a batch")
    eligible = [b["batch_id"] for b in ctx.batches if b["status"] == "HELD"
                or open_approval([e for e in ctx.approvals if e["batch_id"] == b["batch_id"]])]
    last = st.session_state.get("last_recovery_batch")  # keep its result on screen after execution
    choices = sorted(set(eligible) | ({last} if last else set()), reverse=True)
    if ctx.batch != "All batches":
        target = ctx.batch
    elif choices:
        target = st.selectbox("Batch to act on", choices, index=choices.index(last) if last else 0,
                              key=f"rec_batch-{last}")
    else:
        st.info("No batch is waiting for recovery.")
        return
    recovery_panel(ctx, target, f"rec-{target}")


def audit(ctx) -> None:
    rows = m.audit_rows(ctx.approvals, ctx.runs)
    if ctx.batch != "All batches":
        rows = [r for r in rows if r["batch_id"] == ctx.batch]
    left, right = st.columns([3, 2])
    search = left.text_input("Search", placeholder="Actor, batch, reason or ID", key="audit_search").strip().lower()
    actions = right.multiselect("Action", sorted({r["action"] for r in rows}), key="audit_action")
    rows = [r for r in rows if (not actions or r["action"] in actions)
            and (not search or search in " ".join(str(v) for v in r.values()).lower())]
    st.caption(f"{len(rows)} events. Read-only: this app has no write access to any table.")
    ui.table(ui.paginate([{**r, "at": m.when(r["timestamp"])} for r in rows], 20, "audit_page"),
             {"at": "Time (UTC)", "actor": "Actor", "batch_id": "Batch", "incident_id": "Incident",
              "action": "Action", "outcome": "Outcome", "reason": "Reason", "correlation_id": "Audit ID"},
             "No audit events match.")
