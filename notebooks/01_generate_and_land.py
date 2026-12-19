# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Generate and land
# MAGIC
# MAGIC **Purpose:** Creates the schemas and tables if needed and lands one synthetic batch.
# MAGIC
# MAGIC **Inputs (widgets):** `batch_id`, `fault_injection`
# MAGIC
# MAGIC **Output:** Source files in the landing volume
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Load shared setup
# MAGIC %run ./_common

# COMMAND ----------

# DBTITLE 1,Create objects and land a batch
# Set up schemas and tables, then write synthetic source files (with faults if requested).
tt = pipeline()
tt.setup()
print(tt.generate_and_land(p("batch_id"), p("fault_injection").lower() == "true"))
