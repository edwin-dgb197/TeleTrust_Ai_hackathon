# Architecture

```mermaid
flowchart TD
  G[Deterministic generator] --> V[(UC Volume: batch folder + manifest)]
  V -->|checksum, ledger| B[(Bronze: raw lines, append-only)]
  B --> S[Validate, mask, dedup]
  S --> SV[(Silver: masked valid rows)]
  S --> Q[(Quarantine: RESTRICTED)]
  S --> R[(Rule results)]
  SV --> P{Critical failure?}
  R --> P
  P -->|no| Au[(Gold test tables)]
  P -->|yes| H[HELD]
  R --> M[Risk score] --> I[Incident summary: template or endpoint]
  H --> Ap[Request -> approve -> publish valid rows, test mode] --> Au
```

## Decisions
| Decision | Reason | Trade-off |
|---|---|---|
| File manifest + ledger, not Auto Loader | Small batches; each raw line must be kept verbatim; checksums detect changed files | No automatic file discovery or schema tracking |
| Python splits lines; Spark does validation | Keeps bad lines; one set of rules for tests and jobs | Parsing is on the driver: not for large files |
| Native-Spark HMAC | Stable keyed IDs without Python UDFs | Padded key appears in query plans |
| Silver stores only test IDs | Source identifiers stay in Bronze and quarantine | Joining back to source needs the key |
| Insert-only MERGE for Gold; per-batch replace for Silver | Reruns cannot duplicate or silently change published rows | Corrections need a new batch with new business keys |
| Whole batch held on a critical failure | Consumers never get a partial set unknowingly | One bad row delays the batch until approval |
| Recovery = publish valid rows under approval | Retrying unchanged bad data would fail identically | Quarantined rows stay unpublished |
| Prior-batch duplicate and reference checks use earlier ingestions only | Rerunning a batch gives the same result | |

## Task flow and serving
Pipeline job: generate -> ingest -> silver -> gold -> score and summarise (incident creation and
summary share the last task; outputs are live, so there is no refresh task).

```mermaid
flowchart LR
  T[(Delta tables)] --> Views[Masked views in telecom_ops]
  Views --> D[AI/BI dashboard]
  Views --> A[Streamlit app: read only]
  A -->|run job| R[teletrust_recovery job] --> T
```
The app has no write access to any table; the job revalidates state and approver.
