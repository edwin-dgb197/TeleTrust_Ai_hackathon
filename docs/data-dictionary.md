# Data dictionary and rules
Column definitions are in `sql/create_schemas_and_tables.sql` (the DDL the pipeline executes).

| Layer | Tables | Contains |
|---|---|---|
| Bronze | `bronze_{customers,subscriptions,payments}` | Raw line, parsed field map, file, batch, hashes, parse status |
| Silver | `silver_*_valid`, `silver_quarantine`, `silver_quality_results` | Masked rows; rejected rows with reason codes; per-rule counts |
| Gold | `gold_test_*`, `gold_batch_quality_summary`, `gold_anomaly_scores`, `gold_incident_summary` | Test data and metrics, with batch, file, line and run lineage |
| Ops | `ops_pipeline_runs`, `ops_processed_batches`, `ops_incidents`, `ops_approval_audit`, `ops_reprocessing_history` | Run status, ledger, audit |

## Rules (version 1.0)
| Code | Meaning | Severity |
|---|---|---|
| `PARSE_ERROR`, `SCHEMA_MISSING_COLUMN`, `SCHEMA_UNKNOWN_COLUMN` | Unreadable line or contract break | Critical |
| `CUSTOMER_ID_REQUIRED`, `TRANSACTION_ID_REQUIRED` | Missing key | Critical |
| `PAYMENT_AMOUNT_FORMAT`, `PAYMENT_AMOUNT_POSITIVE` | Bad amount | Critical |
| `CUSTOMER_REFERENCE_EXISTS`, `SUBSCRIPTION_REFERENCE_EXISTS` | Unknown reference | Critical |
| other `<FIELD>_REQUIRED`, `*_FORMAT`, `*_ACCEPTED`, `SUBSCRIPTION_AMOUNT_POSITIVE` | Invalid row, quarantined | Error |
| `DUPLICATE_{CUSTOMER,SUBSCRIPTION,TRANSACTION}` | Losing copy quarantined | Warning |
| `PAYMENT_ARRIVED_LATE` | Older than 24 h at ingestion; row stays valid | Warning |
| `SCHEMA_NEW_COLUMN` | `payment_mode` present | Warning |

Duplicate winner: a row without other errors, then latest event time, ingestion time, line number.

## Risk score
Weighted sum of rates (invalid 25, duplicate 20, late 15, missing 10, payment failure 10, schema
change 10, reconciliation gap 10), clamped 0-100. LOW 0-19, MEDIUM 20-49, HIGH 50+. It ranks
operational attention only. It is not a fraud probability or a trained model, and a HELD batch
is not necessarily HIGH.

## Keys, grain and views
| Object | Grain / key |
|---|---|
| Bronze | One source line; `ingest_key` |
| Silver and Gold test tables | One record; test ID (`test_customer_id`, `test_subscription_id`, `test_transaction_id`) |
| Batch summary, anomaly score, incident | One per batch |
| Approval audit | One event; `approval_id` + `event_seq` |
| Run history | One stage attempt |

Added columns: `ops_pipeline_runs.error_category`, `.attempt`; `ops_approval_audit.reason`.
Views (`sql/create_views.sql`): `v_batch_overview`, `v_rule_violations`, `v_masked_evidence`,
`v_risk_components`, `v_approvals`, `v_incidents`, `v_run_history`, `v_lineage`, `v_source_ledger`.
Sensitive: Bronze `raw_payload`, `fields_json` and `silver_quarantine.raw_payload`; no view exposes them.
Rule violations count rule hits; `unique_quarantined` and `unique_affected` count records
(affected = quarantined plus late rows that stayed valid; the batch-wide new-column warning is not counted).
