# Gap assessment and acceptance matrix (2026-12-19)

Baseline before this round: 20 local tests; BATCH-001 published 2000/0/2000; BATCH-002 71/22/49;
five-task job; no dashboard, UI, failure taxonomy, rejected-path run or grants.

Status: PASS (run and checked), PARTIAL, BLOCKED, NOT IMPLEMENTED.

## Functional
| Requirement | Status | Evidence |
|---|---|---|
| Consistent synthetic data | PASS | Unit tests; BATCH-001/003 publish 2000 with no rule failures |
| CSV and JSON ingested | PASS | Bronze counts per batch: 2000 or 71 |
| Bronze keeps payload and metadata | PASS | Every Gold row matches a Bronze line by batch, file, line and hash |
| Nulls, malformed, duplicates, references detected | PASS | 78 violations on each fault batch |
| Quarantine with reason codes | PASS | 22 records per fault batch |
| Consistent masked IDs | PASS | Unit tests |
| Gold holds only eligible synthetic rows | PASS | 0 non-synthetic names, phones, emails or source IDs in Gold customers |
| Clean batch completes | PASS | BATCH-003 |
| Injected fault detected and shown | PASS (local run) | BATCH-004 held; shown in the console; dashboard pages not visually checked |
| Score from persisted features | PASS | `v_risk_components` |
| Summary cites evidence IDs and metrics | PASS | Template; `gold_incident_summary` |
| Dashboard values from persisted tables | PARTIAL | Published; all dataset queries and widget columns resolve; rendering not visually checked |
| Reprocessing adds no duplicates | PASS | Gold keys unique: 1020 / 1020 / 2058 |
| Approval and retry auditable | PASS | `ops_approval_audit`, `ops_pipeline_runs` |
| Reproducible from README | PARTIAL | Commands used here; not tried by another reviewer |

## Reliability
| Requirement | Status | Evidence |
|---|---|---|
| Failed task visible | PASS | BATCH-902 and BATCH-903 runs |
| Transient failure retried safely | PASS | BATCH-901 (simulated): attempt 1 TECHNICAL_TRANSIENT, attempt 2 success, 71 Bronze rows |
| Data-quality failure held, not discarded | PASS | Fault batches HELD with quarantine |
| Reconciliation explains differences | PASS | All six published/held batches reconcile |
| Published rows traceable | PASS | 0 Gold rows without a Bronze source line |
| Same input, same output | PASS | BATCH-004 replay unchanged |
| Rejected request never executes | PASS | BATCH-004: execute after reject refused; 0 published |
| Approved recovery scoped and idempotent | PASS | 49 published; second execute added none |
| Dependency failure blocks publication | PASS | BATCH-903 (simulated): 0 Gold rows until repair |
| Task repair keeps lineage | PASS | BATCH-903 repaired under the same run ID |

## Privacy
| Requirement | Status | Evidence |
|---|---|---|
| No real data | PASS | Generator only |
| No raw personal fields in Gold | PASS | Query above |
| Separate raw and masked access | PARTIAL | App principal limited to 7 masked views; no consumer group exists; one-user workspace, so not tested as another identity |
| No secrets committed or logged | PASS | Key only in the secret scope |
| UI shows masked evidence only | PASS | Views expose no payloads; app reads checked for source IDs |
| AI/Genie cannot read raw evidence | NOT IMPLEMENTED | No model or Genie enabled; the model payload holds aggregates only |

## Interface
| Requirement | Status | Evidence |
|---|---|---|
| Latest status visible | PASS (local run) | Overview screenshot from real data; dashboard rendering not checked |
| Violations vs records distinguished | PASS | `v_batch_overview`; unit test |
| Inspect evidence and risk | PASS (local run) | Incident screenshots from real data |
| Request / approve / reject from the UI | PASS (local run) | Buttons drove the real job on BATCH-901 and BATCH-903; not pressed on the deployed URL |

## Other
| Requirement | Status | Note |
|---|---|---|
| Failure classification and bounded retry | PASS | `failures.py`; platform auto-retry found and disabled |
| Model-written summary | BLOCKED | Needs approval to call an endpoint |
| Genie Agent (optional) | NOT IMPLEMENTED | |
| Notifications | PARTIAL | Email on job failure configured, delivery not confirmed; nothing for HELD |
| Retention | PARTIAL | Documented only; nothing deleted |
| CI/CD | PARTIAL | `scripts/check.sh`; no hosted pipeline (folder is not a git repository) |
| Run link and source columns on dashboard | PARTIAL | Run ID and file names shown; no clickable link |
