# UI redesign plan

Stack kept: Streamlit on Databricks Apps. Data access (`app/backend.py`) and the `teletrust_recovery`
job are unchanged in behaviour. No new table, view or grant.

## Current inventory (before)
| Element | Backed by |
|---|---|
| Batch selector, signed-in user | `v_batch_overview`, `X-Forwarded-Email` |
| Five metrics | `v_batch_overview` |
| Incident tab (summary text, violations, risk, masked rows) | `v_incidents`, `v_rule_violations`, `v_risk_components`, `v_masked_evidence` |
| Recovery tab (request, approve, reject, execute) | recovery job; state from `v_approvals` |
| Audit and runs tab | `v_approvals`, `v_run_history` |

## Planned changes
Sidebar navigation (Overview, Incidents, Data Quality, Pipeline Runs, Datasets and Lineage, Recovery,
Audit Trail, About); page header with batch context and refresh; KPI cards; charts; incident queue with
filters and detail panel; guided recovery steps with confirmation; searchable audit table.

Datasets and Lineage uses batch reconciliation from the views already granted. Row-level lineage
(`v_lineage`, `v_source_ledger`) would need new grants and is left to the dashboard.
The reference screenshots were not received; the design follows the written brief.

## Verification
- 20 app tests; full gate 54 passed, lint and bundle validation clean.
- Local run against the workspace: 8 pages at 1440 px, plus 900 px and 420 px checks, no page errors or
  horizontal page overflow. Search, Inspect and Refresh exercised.
- Recovery: request, reject, approve, execute on BATCH-901 (49 published); request and reject on BATCH-903.
- Not verified: the deployed URL in a signed-in browser, keyboard and screen-reader accessibility,
  behaviour with the warehouse unavailable.
- Screenshots: `docs/screenshots/`. They show the signed-in user's email.
