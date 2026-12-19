# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Bronze ingestion
# MAGIC
# MAGIC **Purpose:** Appends the raw rows of a batch as evidence.
# MAGIC
# MAGIC **Inputs (widgets):** `batch_id`
# MAGIC
# MAGIC **Output:** Bronze tables
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Load shared setup
# MAGIC %run ./_common

# COMMAND ----------

# DBTITLE 1,Ingest the batch into Bronze
# Load raw rows; transient failures are retried.
tt = pipeline()
print(tt.retrying(tt.ingest_bronze, p("batch_id")))
