# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Gold publish
# MAGIC
# MAGIC **Purpose:** Publishes eligible records. A held batch publishes nothing.
# MAGIC
# MAGIC **Inputs (widgets):** `batch_id`
# MAGIC
# MAGIC **Output:** Gold test-data tables
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Load shared setup
# MAGIC %run ./_common

# COMMAND ----------

# DBTITLE 1,Publish eligible records to Gold
# Publish unless blocking rules hold the batch.
tt = pipeline()
print(tt.retrying(tt.publish_gold, p("batch_id")))
