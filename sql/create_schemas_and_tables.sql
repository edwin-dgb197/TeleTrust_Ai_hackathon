-- Executed by teletrust.pipeline.setup(); ${...} placeholders come from configuration.
-- The catalog must already exist. No grants are applied here (see docs/security-and-privacy.md).
CREATE SCHEMA IF NOT EXISTS ${catalog}.${bronze};
CREATE SCHEMA IF NOT EXISTS ${catalog}.${silver};
CREATE SCHEMA IF NOT EXISTS ${catalog}.${gold};
CREATE SCHEMA IF NOT EXISTS ${catalog}.${ops};
CREATE VOLUME IF NOT EXISTS ${catalog}.${bronze}.${volume};

CREATE TABLE IF NOT EXISTS ${catalog}.${bronze}.bronze_customers (batch_id STRING, source_file STRING, source_format STRING, source_system STRING, line_number BIGINT, schema_version STRING, raw_payload STRING, fields_json STRING, record_hash STRING, ingest_key STRING, parse_status STRING, parse_error STRING, event_timestamp STRING, ingestion_timestamp TIMESTAMP);
CREATE TABLE IF NOT EXISTS ${catalog}.${bronze}.bronze_subscriptions LIKE ${catalog}.${bronze}.bronze_customers;
CREATE TABLE IF NOT EXISTS ${catalog}.${bronze}.bronze_payments LIKE ${catalog}.${bronze}.bronze_customers;

CREATE TABLE IF NOT EXISTS ${catalog}.${silver}.silver_customers_valid (batch_id STRING, source_file STRING, line_number BIGINT, record_hash STRING, ingestion_timestamp TIMESTAMP, test_customer_id STRING, customer_name STRING, phone STRING, email STRING, city STRING, created_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS ${catalog}.${silver}.silver_subscriptions_valid (batch_id STRING, source_file STRING, line_number BIGINT, record_hash STRING, ingestion_timestamp TIMESTAMP, test_subscription_id STRING, test_customer_id STRING, plan_name STRING, monthly_amount DECIMAL(10,2), status STRING, start_date DATE);
CREATE TABLE IF NOT EXISTS ${catalog}.${silver}.silver_payments_valid (batch_id STRING, source_file STRING, line_number BIGINT, record_hash STRING, ingestion_timestamp TIMESTAMP, test_transaction_id STRING, test_customer_id STRING, test_subscription_id STRING, amount DECIMAL(10,2), payment_status STRING, payment_timestamp TIMESTAMP, payment_mode STRING, is_late BOOLEAN);
-- RESTRICTED: holds raw payloads of rejected rows.
CREATE TABLE IF NOT EXISTS ${catalog}.${silver}.silver_quarantine (batch_id STRING, source_file STRING, source_record_id STRING, entity_name STRING, line_number BIGINT, raw_payload STRING, reason_codes ARRAY<STRING>, quarantined_at TIMESTAMP, rule_version STRING);
CREATE TABLE IF NOT EXISTS ${catalog}.${silver}.silver_quality_results (result_id STRING, batch_id STRING, entity_name STRING, rule_code STRING, severity STRING, failed_count BIGINT, total_count BIGINT, rule_version STRING);

CREATE TABLE IF NOT EXISTS ${catalog}.${gold}.gold_test_customers (test_customer_id STRING, customer_name STRING, phone STRING, email STRING, city STRING, created_at TIMESTAMP, batch_id STRING, source_file STRING, line_number BIGINT, record_hash STRING, run_id STRING, published_at TIMESTAMP, data_label STRING);
CREATE TABLE IF NOT EXISTS ${catalog}.${gold}.gold_test_subscriptions (test_subscription_id STRING, test_customer_id STRING, plan_name STRING, monthly_amount DECIMAL(10,2), status STRING, start_date DATE, batch_id STRING, source_file STRING, line_number BIGINT, record_hash STRING, run_id STRING, published_at TIMESTAMP, data_label STRING);
CREATE TABLE IF NOT EXISTS ${catalog}.${gold}.gold_test_payments (test_transaction_id STRING, test_customer_id STRING, test_subscription_id STRING, plan_name STRING, amount DECIMAL(10,2), payment_status STRING, payment_timestamp TIMESTAMP, payment_mode STRING, is_late BOOLEAN, batch_id STRING, source_file STRING, line_number BIGINT, record_hash STRING, run_id STRING, published_at TIMESTAMP, data_label STRING);
CREATE TABLE IF NOT EXISTS ${catalog}.${gold}.gold_batch_quality_summary (batch_id STRING, status STRING, records_read BIGINT, records_valid BIGINT, records_quarantined BIGINT, records_published BIGINT, duplicates BIGINT, late_arrivals BIGINT, source_records BIGINT, reconciled BOOLEAN, environment STRING, run_id STRING, updated_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS ${catalog}.${gold}.gold_anomaly_scores (batch_id STRING, risk_score DOUBLE, risk_level STRING, features_json STRING, weights_json STRING, rule_version STRING, run_id STRING, scored_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS ${catalog}.${gold}.gold_incident_summary (incident_id STRING, batch_id STRING, summary_json STRING, payload_json STRING, generator STRING, fallback_reason STRING, prompt_version STRING, generated_at TIMESTAMP);

CREATE TABLE IF NOT EXISTS ${catalog}.${ops}.ops_pipeline_runs (run_id STRING, batch_id STRING, pipeline_name STRING, started_at TIMESTAMP, ended_at TIMESTAMP, status STRING, records_read BIGINT, records_valid BIGINT, records_quarantined BIGINT, records_published BIGINT, error_code STRING, error_message STRING, code_version STRING);
CREATE TABLE IF NOT EXISTS ${catalog}.${ops}.ops_processed_batches (batch_id STRING, manifest_sha STRING, records BIGINT, ingested_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS ${catalog}.${ops}.ops_incidents (incident_id STRING, batch_id STRING, severity STRING, status STRING, affected_datasets STRING, opened_at TIMESTAMP, updated_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS ${catalog}.${ops}.ops_approval_audit (approval_id STRING, event_seq BIGINT, incident_id STRING, batch_id STRING, requested_action STRING, state STRING, actor STRING, execution_mode STRING, execution_result STRING, event_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS ${catalog}.${ops}.ops_reprocessing_history (approval_id STRING, batch_id STRING, run_id STRING, published_before BIGINT, published_after BIGINT, status_before STRING, status_after STRING, executed_at TIMESTAMP);
