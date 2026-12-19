# Demo (about 6 minutes)
Use new batch IDs for a live run; a clean run takes about 3 minutes, a fault run about 2.
Existing prepared batches: BATCH-003 clean, BATCH-004 recovered, BATCH-901 and BATCH-903 HELD.

1. Need: realistic test data without customer information.
2. Dashboard overview, BATCH-003: 2000 read, 2000 published, risk LOW (0.46).
3. Lineage page: source = read = valid + quarantined.
4. Data quality page, BATCH-901: 78 rule violations, 28 affected, 22 quarantined records.
5. Risk page: 22.99 MEDIUM and its components. Say that a held batch is not necessarily HIGH.
6. App, Incidents, INC-BATCH-903: template summary (labelled), affected records, evidence IDs.
7. Recovery page: request, then reject with a note. Status stays HELD, 0 published.
8. Request again, approve, execute: 49 published, 22 still quarantined.
9. Audit Trail: both requests. Pipeline Runs: BATCH-903 dependency failure and repair.
10. Value: defects stopped before publication, traceable and approval-gated recovery.

Steps 7-8 were exercised in a local run of the app (BATCH-901 and BATCH-903), not on the deployed URL.
Executing BATCH-903 uses up the last held batch; generate a new one before another demo.
