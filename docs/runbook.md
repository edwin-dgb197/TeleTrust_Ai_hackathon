# Runbook

## Inspect
- App: <app-url> (sidebar pages; batch selector and Refresh at top right).
- Dashboard: <dashboard-url>

## Recover a HELD batch
In the app's Recovery page (or an incident's Recovery tab): give a reason, tick the review box and request; approve, or reject with a note; confirm and execute.
Each action runs the `teletrust_recovery` job and takes about a minute. From a terminal instead:
```bash
R="python scripts/recovery.py --profile <P> --job-id <recovery job id>"
$R request --batch BATCH-901 --reason "..."
$R approve --approval-id APR-...      # or reject
$R execute --approval-id APR-...
```
Only valid rows are published, in test mode. Quarantined rows stay unpublished; they are not repaired.

## Failure categories (`ops_pipeline_runs.error_category`)
| Category | Meaning | What to do |
|---|---|---|
| SOURCE_DATA_ERROR | Bad values or changed files | Do not retry. Correct the source and send a new batch, or recover |
| SCHEMA_ERROR | Contract break | Review the schema with the source owner |
| TECHNICAL_TRANSIENT | Network, throttling, write conflict | Retried up to 3 attempts (5 s, 10 s backoff) |
| DEPENDENCY_ERROR | Input or prerequisite missing | Restore it, then Repair run |
| UNKNOWN_ERROR | Unclassified | Investigate; never auto-retried |

Platform retries are off (`max_retries: 0`, `disable_auto_optimization: true`); the only automatic
retry is the in-code one above. Repair: job run page > Repair run, or
`databricks jobs repair-run --json '{"run_id":N,"rerun_all_failed_tasks":true,"rerun_dependent_tasks":true}'`.

## Test hooks (dev, BATCH-9xx only)
Job parameter `simulate=transient` or `simulate=dependency`.

## Stop costs
`databricks apps stop teletrust-edwin-a --profile <P>`

## Run the console locally
From `app/`, with `TELETRUST_PROFILE`, `DATABRICKS_WAREHOUSE_ID`, `TELETRUST_CATALOG`, `RECOVERY_JOB_ID`
and `TELETRUST_LOCAL_ACTOR` set: `streamlit run app.py`. `TELETRUST_LOCAL_ACTOR` is ignored inside
Databricks Apps. Actions taken locally are real and are audited under that name.
Screenshots: `python scripts/screenshots.py http://localhost:8501 docs/screenshots` (playwright, Edge).
