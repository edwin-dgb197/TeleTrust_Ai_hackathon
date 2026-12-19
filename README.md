# TeleTrust AI

A synthetic telecom test-data service on Databricks with data-quality gates, privacy-safe outputs,
incident evidence and approval-gated recovery.

Developed by **Edwin A**. This is a hackathon prototype on synthetic data only; it is not production-certified.

## Problem statement

Telecom teams need realistic customer, subscription and payment data to build and test applications, but
using real data exposes personal information. Source data is also often incomplete, duplicated, malformed,
late or structurally changed, and teams need to see what went wrong and recover safely.

The solution has to:
- generate privacy-safe test data in more than one source format;
- keep raw evidence, and separate valid from invalid records without silently dropping any;
- mask identifiers consistently across related tables;
- detect injected faults and score each batch transparently;
- explain incidents using measured facts only;
- show pipeline health and affected batches to an operator;
- recover only with approval, repeatably and with an audit trail.

## Solution

| Need | What was built |
|---|---|
| Test data | Seeded generator for customers (CSV), subscriptions (JSON) and payments (CSV), with optional faults |
| Raw evidence | Bronze Delta tables keep the raw payload, source file, line number and batch |
| Data quality | Silver rules for completeness, format, duplicates, references, lateness and schema changes; failures are quarantined with reason codes |
| Privacy | HMAC-based pseudonymous IDs (key held in a secret scope) and synthetic personal fields |
| Publication | Gold test tables; a batch with a critical failure is held and publishes nothing |
| Risk | A weighted 0-100 heuristic with visible components (LOW, MEDIUM, HIGH) |
| Incidents | Template summaries built from the measured metrics and evidence IDs |
| Reliability | Failure classification, bounded retry, repair-safe stages and idempotent writes |
| Recovery | Request, approve or reject, then execute; test mode only, fully audited |
| Visibility | A Streamlit console on Databricks Apps and an AI/BI dashboard |

### Flow

```
Synthetic generator -> landing volume -> Bronze (raw evidence)
                                            |
                                            v
                              Silver: validate and mask ----> Quarantine
                                            |
                                            v
                        Gold publish (held if a critical rule fails)
                                            |
                                            v
                       Risk score and incident summary -> read-only views
                                            |                  |
                                   AI/BI dashboard      Operations console
                                                               |
                                             Recovery job (request, approve, execute)
```

### Operations console

Overview, Incidents, Data Quality, Pipeline Runs, Recovery, Audit Trail, Datasets and Lineage, and About.
It reads only masked views, and changes data only through the recovery job.

## Folder structure

```
.
|-- app/                  Streamlit console (Databricks App)
|   |-- app.py            Shell, navigation, data loading and actions
|   |-- backend.py        Read-only view queries and recovery job calls
|   |-- model.py          Labels, filtering and grouping (no UI, no I/O)
|   |-- components.py     Design tokens and reusable UI pieces
|   |-- views_ops.py      Overview, quality, runs, lineage, about
|   `-- views_incidents.py  Incidents, recovery, audit
|-- config/               Per-target settings and the quality-rule policy
|-- dashboards/           AI/BI dashboard definition (generated)
|-- data/                 Notes on sample data
|-- docs/                 Architecture, data dictionary, security, runbook, demo script, assessments
|-- notebooks/            Thin orchestration: one notebook per pipeline stage, plus recovery
|-- resources/            Bundle definitions for the app, dashboard and two jobs
|-- scripts/              Quality gate, dashboard builder, recovery CLI, screenshots
|-- sql/                  Schemas, tables, views and dashboard queries
|-- src/teletrust/        Business logic: generator, rules, masking, gold, risk, summaries, approvals
|-- tests/                Unit and console tests
|-- databricks.yml        Bundle with dev and prod targets
`-- pyproject.toml        Python project and test dependencies
```

## Getting started

### Prerequisites
- Databricks CLI with a profile, Unity Catalog, serverless jobs and a catalog where you can create schemas.
- For local tests: Python 3.12, Java 17 and [uv](https://docs.astral.sh/uv/).

### Local tests
```bash
uv venv .venv --python 3.12
uv pip install --python .venv -e ".[dev]"
.venv/Scripts/python -m pytest        # .venv/bin/python on macOS/Linux
```

### Deploy
`DATABRICKS_HOST` and `DATABRICKS_TOKEN` in your shell can override `--profile`; unset them first.
Use `-t dev` or `-t prod`.

```bash
P=<profile>; T=dev
export BUNDLE_VAR_catalog=<existing-catalog> BUNDLE_VAR_warehouse_id=<sql-warehouse-id>

# one time: the masking key (never printed or committed)
databricks secrets create-scope teletrust --profile $P
databricks secrets put-secret teletrust hmac_key --profile $P \
  --string-value "$(python -c 'import secrets;print(secrets.token_hex(32))')"

databricks bundle deploy -t $T --profile $P
databricks bundle run teletrust_pipeline -t $T --profile $P                          # clean batch
databricks bundle run teletrust_pipeline -t $T --profile $P \
  --params batch_id=BATCH-002,fault_injection=true                                   # faulty batch
databricks bundle run teletrust_app -t $T --profile $P
```

Then grant the app's service principal read access to the console views, as described in
[docs/security-and-privacy.md](docs/security-and-privacy.md), and publish the dashboard.

## Expected results (default sizes)

| Batch | Status | Read | Quarantined | Published |
|---|---|---|---|---|
| Clean | PUBLISHED | 2000 | 0 | 2000 |
| Faulty | HELD | 71 | 22 | 0 |
| Faulty, after approved recovery | PUBLISHED_VALID_ONLY_APPROVED | 71 | 22 | 49 |

## Limitations
- Incident summaries are templates; model-written summaries and a Genie Agent are not enabled.
- Approval is a prototype simulation: one person can request and approve, and the recovery job trusts the
  user name passed by the app.
- Retention rules are documented but not automated, and there is no hosted CI.

See [assumptions and limitations](docs/assumptions-and-limitations.md), the
[acceptance matrix](docs/gap-assessment.md) and the [demo script](docs/demo-script.md).
