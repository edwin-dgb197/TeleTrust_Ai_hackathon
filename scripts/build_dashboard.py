"""Generate dashboards/teletrust.lvdash.json. Queries use bare view names (dataset schema = ops)."""
import json
from pathlib import Path

DATASETS = {
    "overview": ("Batch overview", "SELECT * FROM v_batch_overview ORDER BY batch_id"),
    "latest": ("Latest batch", """SELECT batch_id AS latest_batch, publication_type, status AS latest_status,
        records_read, records_published, records_quarantined, unique_affected, rule_violations,
        risk_score, risk_level, reconciled, run_id, started_at, ended_at, duration_seconds
        FROM v_batch_overview ORDER BY updated_at DESC LIMIT 1"""),
    "violations": ("Rule violations", "SELECT * FROM v_rule_violations ORDER BY batch_id, violations DESC"),
    "runs": ("Run history", "SELECT * FROM v_run_history ORDER BY started_at DESC"),
    "ledger": ("Source ledger", "SELECT * FROM v_source_ledger ORDER BY ingested_at"),
    "risk": ("Risk components", "SELECT * FROM v_risk_components ORDER BY batch_id, contribution DESC"),
    "lineage": ("Gold lineage", """SELECT batch_id, dataset, source_file, run_id, COUNT(*) AS gold_rows,
        COUNT(DISTINCT test_key) AS distinct_keys FROM v_lineage GROUP BY batch_id, dataset, source_file, run_id
        ORDER BY batch_id, dataset"""),
    "incidents": ("Incidents", """SELECT incident_id, batch_id, status AS incident_status, severity AS risk_level,
        opened_at, summary_type, latest_approval_state, latest_approval_id, latest_recovery_result,
        get_json_object(payload_json, '$.quarantined_records') AS quarantined_records,
        get_json_object(payload_json, '$.total_records') AS total_records,
        get_json_object(payload_json, '$.risk_score') AS risk_score,
        get_json_object(payload_json, '$.rule_failures') AS rule_codes,
        get_json_object(summary_json, '$.what_happened') AS what_happened,
        get_json_object(summary_json, '$.evidence') AS evidence,
        get_json_object(summary_json, '$.next_checks') AS next_checks
        FROM v_incidents ORDER BY opened_at DESC"""),
    "approvals": ("Approval audit", "SELECT * FROM v_approvals ORDER BY event_at DESC"),
    "evidence": ("Masked evidence", "SELECT * FROM v_masked_evidence ORDER BY batch_id, line_number"),
}


def _query(name, dataset, columns, disaggregated=True):
    return {"name": name, "query": {"datasetName": dataset, "disaggregated": disaggregated,
                                    "fields": [{"name": n, "expression": e} for n, e in columns]}}


def table(dataset, title, columns):
    cols = [(c, f"`{c}`") for c in columns]
    return {"queries": [_query("main_query", dataset, cols)], "spec": {
        "version": 2, "widgetType": "table", "frame": {"showTitle": True, "title": title},
        "encodings": {"columns": [{"fieldName": c, "displayName": c.replace("_", " ")} for c in columns]}}}


def counter(dataset, column, title):
    return {"queries": [_query("main_query", dataset, [(column, f"`{column}`")])], "spec": {
        "version": 2, "widgetType": "counter", "frame": {"showTitle": True, "title": title},
        "encodings": {"value": {"fieldName": column, "displayName": title}}}}


def total(dataset, column, title):
    name = f"sum({column})"
    return {"queries": [_query("main_query", dataset, [(name, f"SUM(`{column}`)")], False)], "spec": {
        "version": 2, "widgetType": "counter", "frame": {"showTitle": True, "title": title},
        "encodings": {"value": {"fieldName": name, "displayName": title}}}}


def bar(dataset, title, x, measures, color=None):
    fields = [(x, f"`{x}`")] + [(f"sum({m})", f"SUM(`{m}`)") for m, _ in measures]
    ys = [{"fieldName": f"sum({m})", "displayName": label} for m, label in measures]
    encodings = {"x": {"fieldName": x, "scale": {"type": "categorical"}, "displayName": x.replace("_", " ")},
                 "y": {"scale": {"type": "quantitative"}, **({"fields": ys} if len(ys) > 1 else ys[0])}}
    if color:
        fields.append((color, f"`{color}`"))
        encodings["color"] = {"fieldName": color, "scale": {"type": "categorical"}, "displayName": color}
    spec = {"version": 3, "widgetType": "bar", "encodings": encodings, "frame": {"showTitle": True, "title": title}}
    if len(ys) > 1:
        spec["mark"] = {"layout": "group"}
    return {"queries": [_query("main_query", dataset, fields, False)], "spec": spec}


def page(name, title, note, rows):
    """rows: list of (height, [(width, widget), ...]); widths in each row sum to 12."""
    layout = [{"widget": {"name": f"{name}-note", "multilineTextboxSpec": {"lines": [f"## {title}\n", "\n", note]}},
               "position": {"x": 0, "y": 0, "width": 12, "height": 2}}]
    y = 2
    for index, (height, widgets) in enumerate(rows):
        x = 0
        for column, (width, widget) in enumerate(widgets):
            layout.append({"widget": {"name": f"{name}-{index}-{column}", **widget},
                           "position": {"x": x, "y": y, "width": width, "height": height}})
            x += width
        assert x == 12, (name, index, x)
        y += height
    return {"name": name, "displayName": title, "pageType": "PAGE_TYPE_CANVAS", "layoutVersion": "GRID_V1",
            "layout": layout}


def filters():
    def widget(name, title, column, datasets, kind="filter-multi-select"):
        queries = [_query(f"{name}_{d}", d, [(column, f"`{column}`")], False) for d in datasets]
        return {"queries": queries, "spec": {
            "version": 2, "widgetType": kind, "frame": {"showTitle": True, "title": title},
            "encodings": {"fields": [{"fieldName": column, "displayName": title, "queryName": q["name"]}
                                     for q in queries]}}}

    items = [
        widget("batch", "Batch", "batch_id",
               ["overview", "violations", "runs", "ledger", "risk", "lineage", "incidents", "approvals", "evidence"]),
        widget("severity", "Risk severity", "risk_level", ["overview", "risk", "incidents"]),
        widget("status", "Batch status", "status", ["overview"]),
        widget("when", "Run start date", "started_at", ["overview", "runs"], "filter-date-range-picker"),
    ]
    return {"name": "filters", "displayName": "Filters", "pageType": "PAGE_TYPE_GLOBAL_FILTERS",
            "layoutVersion": "GRID_V1",
            "layout": [{"widget": {"name": f"filter-{i}", **w}, "position": {"x": 0, "y": i * 2, "width": 2, "height": 2}}
                       for i, w in enumerate(items)]}


def build():
    pages = [
        page("overview", "Pipeline overview",
             "Synthetic test data only. Totals cover the batches selected by the filters. "
             "**Rule violations** count rule hits; **affected** and **quarantined** count distinct records.",
             [(3, [(3, total("overview", "records_read", "Source rows read")),
                   (3, total("overview", "records_published", "Published rows")),
                   (3, total("overview", "records_quarantined", "Quarantined records")),
                   (3, total("overview", "unique_affected", "Affected records"))]),
              (3, [(3, counter("latest", "latest_batch", "Latest batch")),
                   (3, counter("latest", "publication_type", "Latest publication")),
                   (3, counter("latest", "risk_score", "Latest risk score")),
                   (3, counter("latest", "risk_level", "Latest severity"))]),
              (7, [(12, table("overview", "Batches", ["batch_id", "status", "publication_type", "records_read",
                                                      "records_published", "records_quarantined", "reconciled",
                                                      "risk_score", "risk_level", "run_id", "started_at",
                                                      "ended_at", "duration_seconds"]))])]),
        page("quality", "Data quality",
             "A record can break several rules, so violations exceed affected records. Warnings (late, duplicate, "
             "new column) are shown separately from blocking errors and critical failures.",
             [(6, [(6, bar("violations", "Rule violations by rule and severity", "rule_code",
                           [("violations", "Violations")], "severity")),
                   (6, bar("violations", "Violations by quality dimension", "dimension",
                           [("violations", "Violations")], "severity"))]),
              (6, [(12, bar("overview", "Distinct records per batch", "batch_id",
                            [("records_valid", "Valid"), ("unique_quarantined", "Quarantined"),
                             ("unique_affected", "Affected")]))]),
              (6, [(12, table("overview", "Quality counts per batch",
                              ["batch_id", "rule_violations", "blocking_violations", "warning_violations",
                               "unique_affected", "unique_quarantined", "invalid_rate", "duplicates",
                               "late_arrivals"]))]),
              (7, [(12, table("violations", "Rule results (no rows means no violations)",
                              ["batch_id", "entity_name", "rule_code", "dimension", "severity", "violations",
                               "total_count", "result_id"]))])]),
        page("operations", "Pipeline operations",
             "One row per stage attempt. Only TECHNICAL_TRANSIENT failures are retried (at most 3 attempts). "
             "Re-ingesting a batch is safe; the ledger records each batch once.",
             [(8, [(12, table("runs", "Stage runs", ["started_at", "batch_id", "stage", "attempt", "status",
                                                     "error_category", "error_message", "duration_seconds",
                                                     "run_id"]))]),
              (6, [(12, table("ledger", "Processed source batches", ["batch_id", "records", "ingested_at",
                                                                     "manifest_sha"]))])]),
        page("risk", "Anomaly and risk",
             "Weighted sum of rates, 0-100. LOW 0-19, MEDIUM 20-49, HIGH 50+. A prioritisation heuristic: "
             "not a fraud probability and not a trained model.",
             [(6, [(6, bar("overview", "Risk score by batch", "batch_id", [("risk_score", "Risk score")])),
                   (6, bar("risk", "Score contribution by feature", "batch_id",
                           [("contribution", "Points")], "feature"))]),
              (8, [(12, table("risk", "Features, weights and contributions",
                              ["batch_id", "feature", "value", "weight", "contribution", "risk_score",
                               "risk_level"]))])]),
        page("lineage", "Reconciliation and lineage",
             "Source = Bronze read = Silver valid + quarantined. Published equals valid unless the batch is held.",
             [(6, [(12, table("overview", "Source to Gold", ["batch_id", "source_records", "records_read",
                                                             "records_valid", "records_quarantined",
                                                             "records_published", "reconciled", "status"]))]),
              (8, [(12, table("lineage", "Gold rows by source file and run",
                              ["batch_id", "dataset", "source_file", "run_id", "gold_rows", "distinct_keys"]))])]),
        page("incidents", "Incident register",
             "An empty table means no batch has needed an incident. Summaries are labelled MODEL or "
             "TEMPLATE_FALLBACK. Evidence shows masked IDs and rule codes only.",
             [(6, [(12, table("incidents", "Incidents", ["incident_id", "batch_id", "incident_status", "risk_level",
                                                         "risk_score", "summary_type", "opened_at",
                                                         "quarantined_records", "total_records",
                                                         "latest_approval_state", "latest_approval_id"]))]),
              (6, [(12, table("incidents", "Explanation and evidence",
                              ["incident_id", "what_happened", "evidence", "rule_codes", "next_checks",
                               "latest_recovery_result"]))]),
              (6, [(12, table("approvals", "Approval audit", ["event_at", "batch_id", "approval_id", "event_seq",
                                                              "state", "actor", "reason", "execution_result"]))]),
              (7, [(12, table("evidence", "Quarantined records (masked)",
                              ["batch_id", "entity_name", "masked_record_id", "line_number", "reason_codes"]))])]),
    ]
    return {"datasets": [{"name": k, "displayName": v[0], "queryLines": [v[1] + " "]} for k, v in DATASETS.items()],
            "pages": pages + [filters()]}


if __name__ == "__main__":
    target = Path(__file__).parents[1] / "dashboards" / "teletrust.lvdash.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(build(), indent=1), "utf-8", newline="\n")
    print(target)
