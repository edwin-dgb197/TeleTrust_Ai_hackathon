# Databricks notebook source
# MAGIC %md
# MAGIC # Shared setup
# MAGIC
# MAGIC **Purpose:** Common bootstrap included by the other notebooks with `%run`. It declares the widgets, loads the configuration and provides `pipeline()`.
# MAGIC
# MAGIC **Inputs (widgets):** `catalog`, `environment`, `batch_id`, `fault_injection`, `ai_endpoint`, `run_id`, `simulate`
# MAGIC
# MAGIC **Output:** `cfg`, `p()` and `pipeline()` for the calling notebook
# MAGIC
# MAGIC **Developed by:** Edwin A
# MAGIC
# MAGIC Project: TeleTrust AI (synthetic data only).

# COMMAND ----------

# DBTITLE 1,Set up widgets, configuration and pipeline factory
# Declare widgets, load the environment config and define helpers. The HMAC key is read only when asked for.
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.abspath(os.path.join(os.getcwd(), "..", "src")))

for name, default in [("catalog", ""), ("environment", "dev"), ("batch_id", "BATCH-001"),
                      ("fault_injection", "false"), ("ai_endpoint", ""), ("run_id", "manual"),
                      ("simulate", "")]:
    dbutils.widgets.text(name, default)

from teletrust.config import load_config
from teletrust.pipeline import Pipeline

p = lambda name: dbutils.widgets.get(name).strip()
cfg = load_config(os.path.join(os.getcwd(), "..", "config"), p("environment"),
                  catalog=p("catalog"), ai_endpoint=p("ai_endpoint"))


def pipeline(with_key: bool = False) -> Pipeline:
    key = dbutils.secrets.get(cfg.secret_scope, cfg.secret_key).encode() if with_key else None
    return Pipeline(spark, cfg, p("run_id"), key, p("simulate"))
