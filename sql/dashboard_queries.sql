-- Replace <catalog>. Every figure comes from persisted tables.

-- 1. KPI tiles
SELECT count(*) AS batches, sum(records_read) AS records_read, sum(records_valid) AS records_valid,
       sum(records_quarantined) AS records_quarantined, sum(records_published) AS records_published,
       sum(duplicates) AS duplicates, sum(late_arrivals) AS late_arrivals,
       count_if(status = 'HELD') AS held_batches, count_if(NOT reconciled) AS unreconciled_batches,
       max(updated_at) AS as_of, max(environment) AS environment
FROM <catalog>.telecom_gold.gold_batch_quality_summary;

-- 2. Batch run status over time
SELECT started_at, batch_id, pipeline_name, status, records_read, records_published, error_message
FROM <catalog>.telecom_ops.ops_pipeline_runs ORDER BY started_at;

-- 3. Valid vs quarantined by batch
SELECT batch_id, records_valid, records_quarantined, status
FROM <catalog>.telecom_gold.gold_batch_quality_summary ORDER BY batch_id;

-- 4. Quality failures by rule
SELECT rule_code, severity, batch_id, sum(failed_count) AS failures
FROM <catalog>.telecom_silver.silver_quality_results GROUP BY ALL ORDER BY failures DESC;

-- 5. Anomaly risk by batch
SELECT batch_id, risk_score, risk_level, features_json, scored_at
FROM <catalog>.telecom_gold.gold_anomaly_scores ORDER BY batch_id;

-- 6. Source-to-Gold reconciliation
SELECT batch_id, source_records, records_read, records_valid, records_quarantined, records_published,
       reconciled, status
FROM <catalog>.telecom_gold.gold_batch_quality_summary ORDER BY batch_id;

-- 7. Incidents
SELECT i.incident_id, i.batch_id, i.severity, i.status, i.affected_datasets, i.opened_at, s.generator,
       s.summary_json
FROM <catalog>.telecom_ops.ops_incidents i
LEFT JOIN <catalog>.telecom_gold.gold_incident_summary s USING (incident_id)
ORDER BY i.opened_at DESC;
