-- Read models for the dashboard and app. No raw payloads or source identifiers.
CREATE OR REPLACE VIEW ${catalog}.${ops}.v_batch_overview AS
WITH q AS (
  SELECT batch_id, SUM(failed_count) AS rule_violations,
         SUM(CASE WHEN severity = 'WARNING' THEN failed_count ELSE 0 END) AS warning_violations,
         SUM(CASE WHEN severity <> 'WARNING' THEN failed_count ELSE 0 END) AS blocking_violations
  FROM ${catalog}.${silver}.silver_quality_results GROUP BY batch_id),
late AS (
  SELECT batch_id, COUNT(*) AS late_valid FROM ${catalog}.${silver}.silver_payments_valid
  WHERE is_late GROUP BY batch_id),
runs AS (
  SELECT batch_id, run_id, MIN(started_at) AS started_at, MAX(ended_at) AS ended_at
  FROM ${catalog}.${ops}.ops_pipeline_runs GROUP BY batch_id, run_id),
last_run AS (
  SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY batch_id ORDER BY ended_at DESC) AS rn FROM runs) WHERE rn = 1)
SELECT s.batch_id, s.status,
       CASE s.status WHEN 'PUBLISHED' THEN 'Clean' WHEN 'HELD' THEN 'Held'
            WHEN 'PUBLISHED_VALID_ONLY_APPROVED' THEN 'Approved valid-only' ELSE 'Published with warnings' END AS publication_type,
       s.source_records, s.records_read, s.records_valid, s.records_quarantined, s.records_published,
       COALESCE(q.rule_violations, 0) AS rule_violations,
       COALESCE(q.blocking_violations, 0) AS blocking_violations,
       COALESCE(q.warning_violations, 0) AS warning_violations,
       s.records_quarantined AS unique_quarantined,
       s.records_quarantined + COALESCE(late.late_valid, 0) AS unique_affected,
       CASE WHEN s.records_read > 0 THEN s.records_quarantined / s.records_read ELSE 0 END AS invalid_rate,
       s.duplicates, s.late_arrivals, s.reconciled, a.risk_score, a.risk_level, s.environment,
       r.run_id, r.started_at, r.ended_at,
       unix_timestamp(r.ended_at) - unix_timestamp(r.started_at) AS duration_seconds, s.updated_at
FROM ${catalog}.${gold}.gold_batch_quality_summary s
LEFT JOIN ${catalog}.${gold}.gold_anomaly_scores a ON a.batch_id = s.batch_id
LEFT JOIN q ON q.batch_id = s.batch_id
LEFT JOIN late ON late.batch_id = s.batch_id
LEFT JOIN last_run r ON r.batch_id = s.batch_id;

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_rule_violations AS
SELECT result_id, batch_id, entity_name, rule_code, severity,
       CASE WHEN rule_code LIKE '%REQUIRED' THEN 'Completeness'
            WHEN rule_code LIKE 'DUPLICATE%' THEN 'Uniqueness'
            WHEN rule_code LIKE '%REFERENCE_EXISTS' THEN 'Reference integrity'
            WHEN rule_code LIKE '%LATE' THEN 'Freshness'
            WHEN rule_code LIKE 'SCHEMA%' OR rule_code = 'PARSE_ERROR' THEN 'Schema'
            ELSE 'Validity' END AS dimension,
       failed_count AS violations, total_count, rule_version
FROM ${catalog}.${silver}.silver_quality_results;

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_masked_evidence AS
SELECT batch_id, entity_name, source_record_id AS masked_record_id, source_file, line_number,
       concat_ws(', ', reason_codes) AS reason_codes, quarantined_at
FROM ${catalog}.${silver}.silver_quarantine;

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_risk_components AS
SELECT batch_id, risk_score, risk_level, scored_at, feature, value,
       from_json(weights_json, 'map<string,double>')[feature] AS weight,
       value * from_json(weights_json, 'map<string,double>')[feature] AS contribution
FROM (SELECT batch_id, risk_score, risk_level, scored_at, weights_json,
             explode(from_json(features_json, 'map<string,double>')) AS (feature, value)
      FROM ${catalog}.${gold}.gold_anomaly_scores);

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_approvals AS
SELECT approval_id, event_seq, incident_id, batch_id, requested_action, state, actor, reason,
       execution_mode, execution_result, event_at,
       event_seq = MAX(event_seq) OVER (PARTITION BY approval_id) AS is_latest
FROM ${catalog}.${ops}.ops_approval_audit;

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_incidents AS
WITH latest AS (
  SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY batch_id ORDER BY event_at DESC) AS rn
                 FROM ${catalog}.${ops}.ops_approval_audit) WHERE rn = 1)
SELECT i.incident_id, i.batch_id, i.status, i.severity, i.affected_datasets, i.opened_at, i.updated_at,
       CASE WHEN s.generator = 'template_fallback' THEN 'TEMPLATE_FALLBACK' ELSE 'MODEL' END AS summary_type,
       s.generator, s.summary_json, s.payload_json,
       l.approval_id AS latest_approval_id, COALESCE(l.state, 'NOT_REQUESTED') AS latest_approval_state,
       l.execution_result AS latest_recovery_result
FROM ${catalog}.${ops}.ops_incidents i
LEFT JOIN ${catalog}.${gold}.gold_incident_summary s ON s.incident_id = i.incident_id
LEFT JOIN latest l ON l.batch_id = i.batch_id;

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_run_history AS
SELECT run_id, batch_id, pipeline_name AS stage, attempt, status, error_category, error_code,
       error_message, started_at, ended_at,
       unix_timestamp(ended_at) - unix_timestamp(started_at) AS duration_seconds,
       records_read, records_valid, records_quarantined, records_published, code_version
FROM ${catalog}.${ops}.ops_pipeline_runs;

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_lineage AS
SELECT 'customers' AS dataset, test_customer_id AS test_key, batch_id, source_file, line_number, record_hash, run_id, published_at
FROM ${catalog}.${gold}.gold_test_customers
UNION ALL SELECT 'subscriptions', test_subscription_id, batch_id, source_file, line_number, record_hash, run_id, published_at
FROM ${catalog}.${gold}.gold_test_subscriptions
UNION ALL SELECT 'payments', test_transaction_id, batch_id, source_file, line_number, record_hash, run_id, published_at
FROM ${catalog}.${gold}.gold_test_payments;

CREATE OR REPLACE VIEW ${catalog}.${ops}.v_source_ledger AS
SELECT batch_id, manifest_sha, records, ingested_at FROM ${catalog}.${ops}.ops_processed_batches;
