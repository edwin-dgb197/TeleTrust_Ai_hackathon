# Security and privacy
- Output is **synthetic test data**, not anonymised production data.
- Test IDs are HMAC-SHA256 (truncated to 80 bits) with a secret-scope key. Names, phones and emails in
  Silver/Gold are synthesised from the test ID. Changing the key changes every ID, so do not rotate
  it mid-dataset.
- Limitation: the padded key is a literal in Spark plans, visible to anyone who can read query
  profiles. Before any non-synthetic use, replace with a UC Python UDF or a tokenisation service.
- Bronze and `silver_quarantine` hold raw values and are restricted. Incident payloads hold counts,
  rule codes and IDs only; no rows are sent to a model.

## Grants (templates, not applied by the code)
```sql
GRANT USE CATALOG ON CATALOG <catalog> TO `<consumers>`;
GRANT USE SCHEMA, SELECT ON SCHEMA <catalog>.telecom_gold TO `<consumers>`;
-- consumers get nothing on telecom_bronze, telecom_silver or telecom_ops
```
In a single-user workspace the owner sees everything, so separation is not demonstrated.

## Approval limits
Identity comes from `current_user()`, and events are only appended. The demo lets one person request
and approve, and anyone who can write the audit table can forge events. Production needs separation
of duties, server-side authorisation and a protected audit store.

## Applied access controls (2026-12-19, approved by the workspace owner)
Principal: the app service principal `98508bd2-88f2-47b4-acac-99bf8f1f25b9` (app `teletrust-edwin-a`).

| Object | Privilege |
|---|---|
| Catalog `edwin` | USE CATALOG |
| Schema `edwin.telecom_ops` | USE SCHEMA |
| Views `v_batch_overview`, `v_incidents`, `v_rule_violations`, `v_risk_components`, `v_masked_evidence`, `v_approvals`, `v_run_history` | SELECT |
| SQL warehouse | CAN USE |
| Job `teletrust_recovery` | CAN MANAGE RUN |

No grants on Bronze, Silver, Gold, any table, or the secret scope. The pre-existing `account users: BROWSE`
on the catalog (metadata only) was left as is. App permissions: the owner and workspace admins only.

Verified by listing grants. Not verified by signing in as another identity: the workspace has one user.
The recovery job runs as the owner and receives the actor name from the app, so whoever controls the
app's service principal can record a decision under an approver's name. Demo control only.
The `GRANT` templates above for consumer groups are **not** applied (no such group exists).
