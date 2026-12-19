# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Silver validation and masking
# MAGIC
# MAGIC **Purpose:** Applies the quality rules, masks identifiers and quarantines failing records.
# MAGIC
# MAGIC **Inputs (widgets):** `batch_id`
# MAGIC
# MAGIC **Output:** Silver tables, quality results and quarantine
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Load shared setup
# MAGIC %run ./_common

# COMMAND ----------

# DBTITLE 1,Validate, mask and quarantine
# This stage needs the HMAC key from the secret scope; it is never printed.
tt = pipeline(with_key=True)
print(tt.retrying(tt.validate_silver, p("batch_id")))
