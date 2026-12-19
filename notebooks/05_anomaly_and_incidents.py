# Databricks notebook source
# MAGIC %md
# MAGIC # 05 · Risk score and incidents
# MAGIC
# MAGIC **Purpose:** Scores the batch and writes an incident summary when one is warranted.
# MAGIC
# MAGIC **Inputs (widgets):** `batch_id`, `ai_endpoint`
# MAGIC
# MAGIC **Output:** Risk score and incident summary
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Load shared setup
# MAGIC %run ./_common

# COMMAND ----------

# DBTITLE 1,Score the batch and summarise incidents
# Compute the risk score and record any incident.
tt = pipeline()
print(tt.retrying(tt.score_and_summarize, p("batch_id")))
