# Assumptions and limitations
- One user in the workspace: no separation of duties; the same person requests and approves, and access
  could not be tested as another identity.
- The recovery job runs as the owner and trusts the actor name passed by the app. Demo control only.
- Incident summaries use a deterministic template (TEMPLATE_FALLBACK). No model endpoint has been called.
- Genie Agent not built. Dashboard pages not visually verified by the implementer.
- Transient and dependency failures were simulated through a dev-only hook, not real outages.
- BATCH-902 is a deliberately failed, unrepaired test run. BATCH-9xx are test batches.
- One batch per folder; files parsed on the driver; no Auto Loader.
- Lateness is measured from ingestion, so data ingested long after generation shows late payments.
- Referential checks see earlier batches' valid Silver rows, including unpublished rows of a held batch.
- No alert for HELD batches, no retention deletion, no hosted CI, no production target.

## Retention expectations (not enforced)
Synthetic landing files and Gold test data: 30 days. Bronze, quarantine and audit/run tables: 90 days.
Any deletion needs a report-first dry run and explicit approval.

## Environment
Databricks CLI v1.26.0, serverless jobs, one 2X-Small SQL warehouse, Streamlit and SDK pinned in
`app/requirements.txt`.

## Console
- Built on Streamlit: the sidebar collapses to a drawer on narrow screens, and wide tables scroll inside their frame.
- Reads at most 5000 rows per view and caches them for 5 minutes; Refresh reloads.
- Row-level lineage is not in the app (no grant on `v_lineage` or `v_source_ledger`).
