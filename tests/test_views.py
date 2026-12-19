"""Run the read-model SQL on local Spark: violation counts must not be confused with record counts."""
import re

from conftest import AS_OF, KEY
from teletrust import anomaly
from teletrust.generator import generate_batch
from teletrust.pipeline import setup_statements
from teletrust.pipeline_metrics import batch_counts
from teletrust.silver import transform


def test_overview_separates_violations_from_records(spark, cfg, make_bronze):
    out = transform(make_bronze(generate_batch(cfg, "BATCH-004", AS_OF, inject_faults=True)), {}, cfg, KEY)
    counts = batch_counts({k: [r.asDict() for r in v.collect()] for k, v in out.items()})
    out["quality_results"].createOrReplaceTempView("silver_quality_results")
    out["payments"].createOrReplaceTempView("silver_payments_valid")
    spark.sql(f"""create or replace temp view gold_batch_quality_summary as select 'BATCH-004' batch_id,
        'HELD' status, {counts['read']} source_records, {counts['read']} records_read, {counts['valid']} records_valid,
        {counts['quarantined']} records_quarantined, 0 records_published, {counts['duplicates']} duplicates,
        {counts['late']} late_arrivals, true reconciled, 'dev' environment, current_timestamp() updated_at""")
    spark.sql("create or replace temp view gold_anomaly_scores as select 'BATCH-004' batch_id, "
              f"{anomaly.score(anomaly.features(counts))[0]} risk_score, 'MEDIUM' risk_level")
    spark.sql("create or replace temp view ops_pipeline_runs as select 'BATCH-004' batch_id, '1' run_id, "
              "current_timestamp() started_at, current_timestamp() ended_at")
    statement = next(s for s in setup_statements(cfg, "create_views.sql") if "v_batch_overview" in s)
    statement = re.sub(r"unit\.telecom_\w+\.", "", statement).replace("REPLACE VIEW", "REPLACE TEMP VIEW")
    spark.sql(statement)
    row = spark.table("v_batch_overview").first()
    assert row.rule_violations == row.blocking_violations + row.warning_violations
    assert row.unique_quarantined == counts["quarantined"] < row.unique_affected < row.rule_violations


def test_published_and_ui_read_models_have_no_raw_fields(cfg):
    views = " ".join(setup_statements(cfg, "create_views.sql"))
    assert "raw_payload" not in views and "fields_json" not in views
