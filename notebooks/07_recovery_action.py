# Databricks notebook source
# MAGIC %md
# MAGIC # 07 · Recovery action
# MAGIC
# MAGIC **Purpose:** Server side of the recovery workflow, run as its own job (used by the app). All validation happens here.
# MAGIC
# MAGIC **Inputs (widgets):** `action`, `batch_id`, `approval_id`, `reason`, `actor`, `approvers`
# MAGIC
# MAGIC **Output:** JSON result returned to the caller
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Load shared setup
# MAGIC %run ./_common

# COMMAND ----------

# DBTITLE 1,Validate and apply the recovery action
# Require an actor and approvers, run the action and return the result as JSON.
import json

for name in ("action", "approval_id", "reason", "actor", "approvers"):
    dbutils.widgets.text(name, "")
tt, action, actor = pipeline(), p("action"), p("actor")
approvers = tuple(a.strip() for a in p("approvers").split(",") if a.strip())
if not actor or not approvers:
    raise ValueError("actor and approvers are required")

if action == "request":
    result = {"approval_id": tt.request_recovery(p("batch_id"), p("reason"), actor)}
elif action in ("approve", "reject"):
    event = tt.decide_recovery(p("approval_id"), action == "approve", actor, p("reason"), approvers)
    result = {"approval_id": event["approval_id"], "state": event["state"]}
elif action == "execute":
    result = tt.execute_recovery(p("approval_id"), actor, approvers)
else:
    raise ValueError(f"unknown action {action!r}")
dbutils.notebook.exit(json.dumps(result))
