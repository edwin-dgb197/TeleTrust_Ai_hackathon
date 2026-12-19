"""Overview, data quality, pipeline runs, lineage and about pages."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import components as ui
import model as m

SEVERITY_SCALE = alt.Scale(domain=["CRITICAL", "ERROR", "WARNING"],
                           range=[ui.COLORS["bad"], "#e8803a", ui.COLORS["warn"]])


def _in_batch(rows: list[dict], batch: str) -> list[dict]:
    return rows if batch == "All batches" else [r for r in rows if r["batch_id"] == batch]


def _records_chart(batches: list[dict]) -> None:
    if not batches:
        st.info("No batches to chart.")
        return
    frame = pd.DataFrame([{"batch": b["batch_id"], "kind": kind, "records": m.num(b[key])}
                          for b in batches
                          for kind, key in (("Valid", "records_valid"), ("Quarantined", "records_quarantined"))])
    ui.chart(alt.Chart(frame).mark_bar().encode(
        x=alt.X("batch:N", title=None), y=alt.Y("records:Q", title="Records"),
        color=alt.Color("kind:N", scale=alt.Scale(domain=["Valid", "Quarantined"],
                                                  range=[ui.ACCENT, ui.COLORS["bad"]])),
        tooltip=["batch", "kind", "records"]))


def _violations_chart(violations: list[dict], by: str = "rule_code") -> None:
    if not violations:
        st.info("No rule violations for this selection.")
        return
    frame = pd.DataFrame([{by: v[by], "severity": v["severity"], "violations": m.num(v["violations"])}
                          for v in violations])
    ui.chart(alt.Chart(frame).mark_bar().encode(
        y=alt.Y(f"{by}:N", title=None, sort="-x", axis=alt.Axis(labelLimit=260, labelOverlap=False)),
        x=alt.X("sum(violations):Q", title="Violations"),
        color=alt.Color("severity:N", scale=SEVERITY_SCALE),
        tooltip=[by, "severity", alt.Tooltip("sum(violations):Q", title="violations")]), 260)


def overview(ctx) -> None:
    batches = ctx.batches
    if not batches:
        st.info("No batches yet. Run the pipeline job first.")
        return
    chosen = _in_batch(batches, ctx.batch)
    latest = max(chosen, key=lambda b: str(b["updated_at"]))
    open_count = sum(i["status"] == "OPEN" for i in _in_batch(ctx.incidents, ctx.batch))
    scope = "all batches" if ctx.batch == "All batches" else ctx.batch

    def total(key):
        return f"{int(sum(m.num(b[key]) for b in chosen)):,}"

    status, tone = m.label(m.BATCH_STATUS, latest["status"])
    ui.kpis([
        ("Latest batch", latest["batch_id"], ui.badge(status, tone), f"Stored status: {latest['status']}"),
        ("Rows ingested", total("records_read"), f"records, {scope}", "Rows read into Bronze"),
        ("Published", total("records_published"), f"records, {scope}", "Rows in Gold test tables"),
        ("Quarantined", total("records_quarantined"), f"records, {scope}", "Distinct records held back"),
        ("Open incidents", open_count, scope, "Incidents with status OPEN"),
        ("Risk score", f"{m.num(latest['risk_score']):.2f}",
         ui.badge(latest["risk_level"], m.SEVERITY_TONE.get(latest["risk_level"], "muted")),
         "Weighted 0-100 heuristic for the latest batch. LOW 0-19, MEDIUM 20-49, HIGH 50+. Not a probability."),
    ])

    left, right = st.columns(2)
    with left:
        st.subheader("Valid and quarantined records by batch")
        _records_chart(chosen)
    with right:
        st.subheader("Risk score by batch")
        frame = pd.DataFrame([{"batch": b["batch_id"], "score": m.num(b["risk_score"]), "level": b["risk_level"]}
                              for b in chosen])
        base = alt.Chart(frame).encode(x=alt.X("batch:N", title=None),
                                       y=alt.Y("score:Q", title="Risk score"), tooltip=["batch", "score", "level"])
        ui.chart(base.mark_line(color=ui.ACCENT) + base.mark_point(size=80, filled=True, color=ui.ACCENT))
        if len(chosen) < 2:
            st.caption("One batch only: more history is needed to show a trend.")

    left, right = st.columns(2)
    with left:
        st.subheader("Job run outcomes over time")
        runs = m.job_runs(_in_batch(ctx.runs, ctx.batch))
        if runs:
            frame = pd.DataFrame([{"time": str(r["started_at"]), "batch": r["batch_id"], "outcome": r["outcome"],
                                   "tone": r["tone"]} for r in runs])
            outcomes = sorted(set(frame["outcome"]))
            colors = [ui.COLORS[next(r["tone"] for r in runs if r["outcome"] == o)] for o in outcomes]
            ui.chart(alt.Chart(frame).mark_point(filled=True, size=110).encode(
                x=alt.X("time:T", title="Started (UTC)", scale=alt.Scale(type="utc")), y=alt.Y("batch:N", title=None),
                color=alt.Color("outcome:N", scale=alt.Scale(domain=outcomes, range=colors), legend=alt.Legend(columns=1)),
                shape=alt.Shape("outcome:N", legend=alt.Legend(columns=1)), tooltip=["batch", "outcome", alt.Tooltip("time:T", title="started")]))
        else:
            st.info("No runs recorded.")
    with right:
        st.subheader("Rule violations by rule")
        _violations_chart(_in_batch(ctx.violations, ctx.batch))

    st.subheader("Recent batches")
    ui.table([{**b, "state": m.label(m.BATCH_STATUS, b["status"])[0], "at": m.when(b["updated_at"]),
               "score": round(m.num(b["risk_score"]), 2)}
              for b in sorted(chosen, key=lambda b: str(b["updated_at"]), reverse=True)],
             {"batch_id": "Batch", "state": "Status", "records_read": "Read", "records_published": "Published",
              "records_quarantined": "Quarantined", "score": "Risk", "risk_level": "Severity", "at": "Updated (UTC)"},
             "No batches.")
    st.subheader("Recent incidents")
    recent = m.filter_incidents(_in_batch(ctx.incidents, ctx.batch))[:5]
    if not recent:
        st.info("No incidents. Clean batches do not open one.")
    for incident in recent:
        left, right = st.columns([5, 1])
        status, tone = m.label(m.INCIDENT_STATUS, incident["status"])
        with left:
            ui.html(f"<b>{incident['incident_id']}</b> &nbsp; {ui.badge(status, tone)}"
                    f"{ui.badge(incident['severity'], m.SEVERITY_TONE.get(incident['severity'], 'muted'))}"
                    f" <span class='tt-sub'>{m.humanize(m.primary_rule(incident))} · {m.when(incident['opened_at'])}</span>")
        right.button("Inspect", key=f"inspect-{incident['incident_id']}", on_click=ctx.open_incident,
                     args=(incident["incident_id"],))


def quality(ctx) -> None:
    chosen = _in_batch(ctx.batches, ctx.batch)
    violations = _in_batch(ctx.violations, ctx.batch)

    def total(key):
        return f"{int(sum(m.num(b[key]) for b in chosen)):,}"

    ui.kpis([
        ("Rule violations", total("rule_violations"), "rule hits", "One record can break several rules"),
        ("Affected records", total("unique_affected"), "distinct records", "Quarantined plus late rows kept as valid"),
        ("Quarantined records", total("records_quarantined"), "distinct records", "Records held back"),
        ("Published records", total("records_published"), "eligible rows in Gold", "Zero while a batch is held"),
    ])
    st.caption("These counts are not interchangeable: warnings do not quarantine a record, and one record "
               "can violate several rules.")
    left, right = st.columns(2)
    with left:
        st.subheader("Violations by quality dimension")
        _violations_chart(violations, "dimension")
    with right:
        st.subheader("Violations by rule")
        _violations_chart(violations)
    st.subheader("Trend across batches")
    _records_chart(ctx.batches)
    st.subheader("Rule results")
    severity = st.multiselect("Severity", ["CRITICAL", "ERROR", "WARNING"], key="quality_severity")
    rows = [v for v in violations if not severity or v["severity"] in severity]
    ui.table(ui.paginate(rows, 15, "quality_page"),
             {"batch_id": "Batch", "entity_name": "Dataset", "rule_code": "Rule", "dimension": "Dimension",
              "severity": "Severity", "violations": "Violations", "total_count": "Rows checked"},
             "No rule violations for this selection.")
    st.subheader("Quarantined records (masked)")
    ui.table(ui.paginate(_in_batch(ctx.evidence, ctx.batch), 10, "quality_evidence_page"),
             {"batch_id": "Batch", "entity_name": "Dataset", "masked_record_id": "Masked record",
              "reason_codes": "Reason codes", "line_number": "Source line"}, "Nothing quarantined.")


def runs(ctx) -> None:
    jobs = m.job_runs(_in_batch(ctx.runs, ctx.batch))
    ui.kpis([
        ("Job runs", len(jobs), "recorded", "Grouped from stage attempts"),
        ("With failures", sum(j["tone"] == "bad" for j in jobs), "runs", "A stage's last attempt failed"),
        ("Held", sum(j["tone"] == "warn" for j in jobs), "runs", "Stopped by data-quality rules"),
        ("Retried or repaired", sum(j["retried"] for j in jobs), "runs", "More than one attempt of a stage"),
    ])
    st.subheader("Run history")
    ui.table(ui.paginate([{**j, "start": m.when(j["started_at"]), "end": m.when(j["ended_at"]),
                           "secs": int(j["duration_seconds"])} for j in jobs], 12, "runs_page"),
             {"batch_id": "Batch", "run_id": "Run ID", "kind": "Type", "outcome": "Outcome", "start": "Started (UTC)",
              "end": "Ended (UTC)", "secs": "Stage seconds", "attempts": "Attempts"}, "No runs recorded.")
    if not jobs:
        return
    st.subheader("Task flow")
    index = st.selectbox("Run", range(len(jobs)), key="run_pick",
                         format_func=lambda i: f"{jobs[i]['batch_id']} · {jobs[i]['outcome']} · "
                                               f"{m.when(jobs[i]['started_at'])}")
    job = jobs[index or 0]
    final = {s["stage"]: s for s in job["stages"]}
    ui.html('<div class="tt-steps">' + " &rarr; ".join(
        ui.badge(f"{m.humanize(s)}: {m.run_label(final[s])[0] if s in final else 'not run'}",
                 m.run_label(final[s])[1] if s in final else "muted") for s in m.STAGES) + "</div>")
    ui.table([{**s, "result": m.run_label(s)[0], "start": m.when(s["started_at"])} for s in job["stages"]],
             {"stage": "Stage", "attempt": "Attempt", "result": "Result", "error_category": "Error category",
              "start": "Started (UTC)", "duration_seconds": "Seconds"}, "No stages.")
    failures = [s for s in job["stages"] if s.get("error_message")]
    if failures:
        with st.expander("Technical error details"):
            for stage in failures:
                st.text(f"{stage['stage']} (attempt {stage['attempt']}): {stage['error_message'][:300]}")
    incident = next((i for i in ctx.incidents if i["batch_id"] == job["batch_id"]), None)
    if incident:
        st.button(f"Inspect {incident['incident_id']}", on_click=ctx.open_incident, args=(incident["incident_id"],))


def lineage(ctx) -> None:
    chosen = _in_batch(ctx.batches, ctx.batch)
    st.subheader("Source to published reconciliation")
    ui.table([{**b, "ok": "Reconciled" if m.flag(b["reconciled"]) else "Mismatch",
               "state": m.label(m.BATCH_STATUS, b["status"])[0]} for b in chosen],
             {"batch_id": "Batch", "source_records": "Source rows", "records_read": "Bronze",
              "records_valid": "Silver valid", "records_quarantined": "Quarantine", "records_published": "Gold",
              "ok": "Check", "state": "Status"}, "No batches.")
    st.caption("Source = Bronze = Silver valid + quarantine. Gold equals Silver valid unless the batch is held.")
    st.subheader("Records per stage")
    if chosen:
        frame = pd.DataFrame([{"batch": b["batch_id"], "stage": name, "order": n, "records": m.num(b[key])}
                              for b in chosen for n, (name, key) in enumerate(
                                  [("Source", "source_records"), ("Silver valid", "records_valid"),
                                   ("Published", "records_published")])])
        ui.chart(alt.Chart(frame).mark_bar().encode(
            x=alt.X("batch:N", title=None), y=alt.Y("records:Q", title="Records"), xOffset=alt.XOffset("order:O"),
            color=alt.Color("stage:N", sort=["Source", "Silver valid", "Published"],
                            scale=alt.Scale(range=["#9aa5b1", "#2f6fd6", ui.ACCENT])),
            tooltip=["batch", "stage", "records"]))
    st.info("Row-level lineage (source file, line and hash for every Gold row) is on the AI/BI dashboard. "
            "This app has not been granted access to it.")


def about(ctx) -> None:
    ui.section("What this is", "TeleTrust AI: a prototype telecom test-data service on synthetic data only. "
                               "It is not production-certified.")
    ui.section("Recovery", "Test mode only. It publishes the valid rows of a held batch after approval. It never "
                           "changes source files or raw evidence, and it does not repair quarantined records.")
    ui.section("Approval", "Prototype simulation: the workspace has no separate approver role, the same person may "
                           "request and approve, and the recovery job trusts the signed-in name passed by the app.")
    ui.section("Data shown", "Masked views only. No raw payloads, source identifiers or secrets.")
    ui.section("Risk score", "Weighted rates, 0-100: LOW 0-19, MEDIUM 20-49, HIGH 50+. Not a fraud probability "
                             "and not a trained model.")
