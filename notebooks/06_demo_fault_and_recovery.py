# Databricks notebook source
# MAGIC %md
# MAGIC # 06 · Demo: inspect and recover
# MAGIC
# MAGIC **Purpose:** Manual notebook to inspect an incident and request, approve, reject or execute a test-mode publish.
# MAGIC
# MAGIC **Inputs (widgets):** `batch_id`, `action`, `approval_id`, `reason`
# MAGIC
# MAGIC **Output:** Recovery events and masked inspection tables
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Load shared setup
# MAGIC %run ./_common

# COMMAND ----------

# DBTITLE 1,Run the chosen recovery action
# `inspect` changes nothing; the other actions record a recovery step.
dbutils.widgets.dropdown("action", "inspect", ["inspect", "request", "approve", "reject", "execute"])
dbutils.widgets.text("approval_id", "")
dbutils.widgets.text("reason", "")
tt, batch = pipeline(), p("batch_id")
action = p("action")

if action == "request":
    print("approval_id:", tt.request_recovery(batch, p("reason")))
elif action in ("approve", "reject"):
    print(tt.decide_recovery(p("approval_id"), action == "approve"))
elif action == "execute":
    print(tt.execute_recovery(p("approval_id")))

# COMMAND ----------

# DBTITLE 1,Inspect batch results
# Aggregates, reason codes and masked IDs only; raw payloads are deliberately not selected.
from teletrust.config import check_batch_id

where = f"batch_id = '{check_batch_id(batch)}'"
for layer, table, columns in [
    ("gold", "gold_batch_quality_summary", "*"),
    ("gold", "gold_anomaly_scores", "risk_score, risk_level, features_json"),
    ("gold", "gold_incident_summary", "incident_id, generator, summary_json"),
    ("silver", "silver_quality_results", "result_id, severity, failed_count, total_count"),
    ("silver", "silver_quarantine", "entity_name, source_record_id, line_number, reason_codes"),
    ("ops", "ops_approval_audit", "approval_id, event_seq, state, actor, event_at"),
]:
    print(table)
    display(spark.sql(f"SELECT {columns} FROM {cfg.table(layer, table)} WHERE {where}"))
