"""Delta I/O around the pure transforms. Every stage is safe to run again for the same batch.

Bronze: insert-only MERGE on ingest_key.  Silver and batch metrics: replace that batch only.
Gold: insert-only MERGE on the business key.  Audit and run tables: append.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from string import Template

from pyspark.sql import DataFrame, functions as F

from . import __version__, anomaly, approvals, gold, summarizer
from .config import Config, check_batch_id
from .failures import DependencyError, SourceDataError, classify, hold_category, with_retry
from .files import SOURCES, parse_source
from .generator import generate_batch
from .pipeline_metrics import batch_counts
from .silver import ENTITIES, transform

SQL_DIR = Path(__file__).parents[2] / "sql"
GOLD_KEYS = {"customers": "test_customer_id", "subscriptions": "test_subscription_id",
             "payments": "test_transaction_id"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# Columns added after the first release; applied to existing tables without rewriting data.
ADDED_COLUMNS = {"ops_pipeline_runs": {"error_category": "STRING", "attempt": "INT"},
                 "ops_approval_audit": {"reason": "STRING"}}


def setup_statements(c: Config, script: str = "create_schemas_and_tables.sql") -> list[str]:
    raw = (SQL_DIR / script).read_text("utf-8")
    body = "\n".join(line for line in raw.splitlines() if not line.startswith("--"))  # before substituting
    sql = Template(body).substitute(catalog=c.catalog, bronze=c.schema_bronze, silver=c.schema_silver,
                                    gold=c.schema_gold, ops=c.schema_ops, volume=c.volume_name)
    return [s.strip() for s in sql.split(";") if s.strip()]


class Pipeline:
    def __init__(self, spark, cfg: Config, run_id: str = "manual", hmac_key: bytes | None = None,
                 simulate: str = ""):
        self.spark, self.cfg, self.run_id, self.key = spark, cfg, run_id or "manual", hmac_key
        self.simulate, self.attempt = simulate, 1

    def retrying(self, stage, batch_id: str):
        """Run a stage, retrying only transient technical failures. Each attempt is logged."""
        def call(attempt):
            self.attempt = attempt
            return stage(batch_id)
        return with_retry(call)

    def _inject(self, stage: str, batch_id: str) -> None:
        """Test hook, limited to dev and batch numbers 900+."""
        if not self.simulate:
            return
        if self.cfg.environment != "dev" or int(batch_id.split("-")[1]) < 900:
            raise ValueError("simulate is only allowed in dev for BATCH-9xx")
        if self.simulate == "transient" and stage == "ingest_bronze" and self.attempt == 1:
            raise ConnectionError("SIMULATED: connection reset")
        if self.simulate == "dependency" and stage == "validate_and_mask_silver":
            raise DependencyError("SIMULATED: required upstream service unavailable")

    # ---- helpers ---------------------------------------------------------
    def _rows(self, table: str, batch_id: str) -> list[dict]:
        df = self.spark.table(table).where(F.col("batch_id") == batch_id)
        return [r.asDict() for r in df.collect()]

    def _frame(self, table: str, rows: list[dict]) -> DataFrame:
        schema = self.spark.table(table).schema
        return self.spark.createDataFrame([tuple(r.get(f.name) for f in schema.fields) for r in rows], schema)

    def _replace_batch(self, table: str, df: DataFrame, batch_id: str) -> None:
        (df.select(*self.spark.table(table).columns).write.mode("overwrite")
         .option("replaceWhere", f"batch_id = '{check_batch_id(batch_id)}'").saveAsTable(table))

    def _append(self, table: str, rows: list[dict]) -> None:
        self._frame(table, rows).write.mode("append").saveAsTable(table)

    def _merge_new(self, table: str, df: DataFrame, key: str) -> None:
        """Insert rows whose key is absent. Existing rows are never changed."""
        view = f"_tt_src_{uuid.uuid4().hex}"
        df.createOrReplaceTempView(view)
        self.spark.sql(f"MERGE INTO {table} t USING {view} s ON t.{key} = s.{key} WHEN NOT MATCHED THEN INSERT *")
        self.spark.catalog.dropTempView(view)

    @contextmanager
    def run_log(self, stage: str, batch_id: str):
        """Record success or failure of a stage; failures are re-raised so the task fails."""
        row = {"run_id": self.run_id, "batch_id": check_batch_id(batch_id), "pipeline_name": stage,
               "started_at": _now(), "status": "SUCCESS", "code_version": __version__, "attempt": self.attempt}
        try:
            self._inject(stage, batch_id)
            yield row
        except Exception as exc:
            row.update(status="FAILED", error_code=type(exc).__name__, error_message=str(exc)[:500],
                       error_category=classify(exc))
            raise
        finally:
            row["ended_at"] = _now()
            self._append(self.cfg.table("ops", "ops_pipeline_runs"), [row])

    # ---- stages ----------------------------------------------------------
    def setup(self) -> None:
        for statement in setup_statements(self.cfg):
            self.spark.sql(statement)
        for name, columns in ADDED_COLUMNS.items():
            table = self.cfg.table("ops", name)
            missing = {c: t for c, t in columns.items() if c not in self.spark.table(table).columns}
            if missing:
                spec = ", ".join(f"{c} {t}" for c, t in missing.items())
                self.spark.sql(f"ALTER TABLE {table} ADD COLUMNS ({spec})")
        for statement in setup_statements(self.cfg, "create_views.sql"):
            self.spark.sql(statement)

    def generate_and_land(self, batch_id: str, inject_faults: bool = False) -> dict:
        """Never rewrites a landed batch: its files are the evidence."""
        folder = Path(self.cfg.landing_path(batch_id))
        manifest = folder / "manifest.json"
        if manifest.exists():
            existing = json.loads(manifest.read_text("utf-8"))
            if existing["fault_injection"] != inject_faults:
                raise SourceDataError(f"{batch_id} already landed with fault_injection={existing['fault_injection']}; "
                                 "use a new batch_id")
            return existing
        files = generate_batch(self.cfg, batch_id, _now().replace(microsecond=0), inject_faults)
        folder.mkdir(parents=True, exist_ok=True)
        for name in sorted(files, key=lambda n: n == "manifest.json"):  # manifest last marks completion
            (folder / name).write_bytes(files[name].encode("utf-8"))
        return json.loads(files["manifest.json"])

    def ingest_bronze(self, batch_id: str) -> dict:
        folder = Path(self.cfg.landing_path(batch_id))
        ledger = self.cfg.table("ops", "ops_processed_batches")
        with self.run_log("ingest_bronze", batch_id) as run:
            manifest_bytes = (folder / "manifest.json").read_bytes()
            manifest, sha = json.loads(manifest_bytes), hashlib.sha256(manifest_bytes).hexdigest()
            seen = self._rows(ledger, batch_id)
            if seen and seen[0]["manifest_sha"] != sha:
                raise SourceDataError(f"{batch_id} was ingested from different files; use a new batch_id")
            total, now = 0, _now()
            for entity, (name, _, _) in SOURCES.items():
                data = (folder / name).read_bytes()
                if hashlib.sha256(data).hexdigest() != manifest["files"][name]["sha256"]:
                    raise SourceDataError(f"checksum mismatch for {batch_id}/{name}")
                records = parse_source(entity, data.decode("utf-8"), batch_id, manifest["schema_version"])
                table = self.cfg.table("bronze", f"bronze_{entity}")
                self._merge_new(table, self._frame(table, [{**r, "ingestion_timestamp": now} for r in records]),
                                "ingest_key")
                total += len(records)
            if not seen:  # ledger only after every file is in
                self._append(ledger, [{"batch_id": batch_id, "manifest_sha": sha, "records": total,
                                       "ingested_at": now}])
            run["records_read"] = total
        return {"batch_id": batch_id, "records": total, "already_ingested": bool(seen)}

    def validate_silver(self, batch_id: str) -> dict:
        if not self.key:
            raise ValueError("an HMAC key is required (see README: secret setup)")
        with self.run_log("validate_and_mask_silver", batch_id) as run:
            ledger = self._rows(self.cfg.table("ops", "ops_processed_batches"), batch_id)
            if not ledger:
                raise DependencyError(f"{batch_id} has not been ingested")
            bronze = {e: self.spark.table(self.cfg.table("bronze", f"bronze_{e}")).where(F.col("batch_id") == batch_id)
                      for e in ENTITIES}
            # Only batches ingested before this one count as prior, so a rerun gives the same answer.
            earlier = (self.spark.table(self.cfg.table("ops", "ops_processed_batches"))
                       .where(F.col("ingested_at") < F.lit(ledger[0]["ingested_at"])).select("batch_id"))
            prior = {e: self.spark.table(self.cfg.table("silver", f"silver_{e}_valid"))
                     .join(earlier, "batch_id", "left_semi") for e in ENTITIES}
            out = transform(bronze, prior, self.cfg, self.key)
            for entity in ENTITIES:
                self._replace_batch(self.cfg.table("silver", f"silver_{entity}_valid"), out[entity], batch_id)
            for name in ("quarantine", "quality_results"):
                self._replace_batch(self.cfg.table("silver", f"silver_{name}"), out[name], batch_id)
            counts = batch_counts(self._silver(batch_id))
            run.update(records_read=counts["read"], records_valid=counts["valid"],
                       records_quarantined=counts["quarantined"])
        return counts

    def _silver(self, batch_id: str) -> dict[str, list[dict]]:
        names = {e: f"silver_{e}_valid" for e in ENTITIES}
        names |= {"quarantine": "silver_quarantine", "quality_results": "silver_quality_results"}
        return {k: self._rows(self.cfg.table("silver", v), batch_id) for k, v in names.items()}

    def _approved(self, batch_id: str) -> bool:
        """Approval alone publishes nothing: only an executed recovery keeps a batch released."""
        return any(r["state"] == "EXECUTED"
                   for r in self._rows(self.cfg.table("ops", "ops_approval_audit"), batch_id))

    def _published_count(self, batch_id: str) -> int:
        return sum(self.spark.table(self.cfg.table("gold", f"gold_test_{e}"))
                   .where(F.col("batch_id") == batch_id).count() for e in ENTITIES)

    def publish_gold(self, batch_id: str, approved: bool = False) -> dict:
        with self.run_log("publish_gold", batch_id) as run:
            silver = self._silver(batch_id)
            results, counts = silver["quality_results"], batch_counts(silver)
            status = gold.publication_status(results, approved or self._approved(batch_id))
            source = sum(r["records"] for r in self._rows(self.cfg.table("ops", "ops_processed_batches"), batch_id))
            if status != gold.HELD:
                for entity in ENTITIES:  # parents first
                    df = (self.spark.table(self.cfg.table("silver", f"silver_{entity}_valid"))
                          .where(F.col("batch_id") == batch_id))
                    if entity == "payments":
                        plans = self.spark.table(self.cfg.table("silver", "silver_subscriptions_valid"))
                        df = df.join(plans.select("test_subscription_id", "plan_name").distinct(),
                                     "test_subscription_id", "left")
                    df = (df.withColumn("run_id", F.lit(self.run_id)).withColumn("published_at", F.current_timestamp())
                          .withColumn("data_label", F.lit("SYNTHETIC_TEST_DATA")))
                    table = self.cfg.table("gold", f"gold_test_{entity}")
                    self._merge_new(table, df.select(*self.spark.table(table).columns), GOLD_KEYS[entity])
            published = self._published_count(batch_id)
            # source = bronze (nothing lost) = valid + quarantined; published = valid unless held
            reconciled = (source == counts["read"] == counts["valid"] + counts["quarantined"]
                          and published == (0 if status == gold.HELD else counts["valid"]))
            summary = self.cfg.table("gold", "gold_batch_quality_summary")
            self._replace_batch(summary, self._frame(summary, [{
                "batch_id": batch_id, "status": status, "records_read": counts["read"],
                "records_valid": counts["valid"], "records_quarantined": counts["quarantined"],
                "records_published": published, "duplicates": counts["duplicates"],
                "late_arrivals": counts["late"], "source_records": source, "reconciled": reconciled,
                "environment": self.cfg.environment, "run_id": self.run_id, "updated_at": _now()}]), batch_id)
            run.update(status="HELD" if status == gold.HELD else "SUCCESS", records_read=counts["read"],
                       error_category=hold_category(results) if status == gold.HELD else None,
                       records_valid=counts["valid"], records_quarantined=counts["quarantined"],
                       records_published=published)
        return {"batch_id": batch_id, "status": status, "published": published, "reconciled": reconciled}

    def score_and_summarize(self, batch_id: str) -> dict:
        with self.run_log("score_and_summarize", batch_id):
            silver = self._silver(batch_id)
            results, counts = silver["quality_results"], batch_counts(silver)
            status = self._rows(self.cfg.table("gold", "gold_batch_quality_summary"), batch_id)[0]["status"]
            values = anomaly.features(counts)
            risk, level = anomaly.score(values, self.cfg.weights, self.cfg.low_max, self.cfg.medium_max)
            table = self.cfg.table("gold", "gold_anomaly_scores")
            self._replace_batch(table, self._frame(table, [{
                "batch_id": batch_id, "risk_score": risk, "risk_level": level,
                "features_json": json.dumps(values),
                "weights_json": json.dumps(self.cfg.weights or anomaly.DEFAULT_WEIGHTS),
                "rule_version": self.cfg.rule_version, "run_id": self.run_id, "scored_at": _now()}]), batch_id)
            if status == gold.PUBLISHED:  # clean batch: no incident
                return {"batch_id": batch_id, "risk_score": risk, "risk_level": level, "incident_id": None}
            payload = gold.incident_payload(batch_id, status, counts, results, risk, level)
            summary, label, reason = summarizer.summarize(payload, self.cfg.ai_endpoint)
            table = self.cfg.table("gold", "gold_incident_summary")
            self._replace_batch(table, self._frame(table, [{
                "incident_id": payload["incident_id"], "batch_id": batch_id,
                "summary_json": json.dumps(summary), "payload_json": json.dumps(payload), "generator": label,
                "fallback_reason": reason, "prompt_version": self.cfg.prompt_version,
                "generated_at": _now()}]), batch_id)
            incidents = self.cfg.table("ops", "ops_incidents")
            self._merge_new(incidents, self._frame(incidents, [{
                "incident_id": payload["incident_id"], "batch_id": batch_id, "severity": level,
                "status": "OPEN", "affected_datasets": ",".join(payload["affected_datasets"]),
                "opened_at": _now(), "updated_at": _now()}]), "incident_id")
        return {"batch_id": batch_id, "risk_score": risk, "risk_level": level,
                "incident_id": payload["incident_id"], "generator": label}

    # ---- approval-gated recovery ------------------------------------------
    def _current_user(self) -> str:
        return self.spark.sql("SELECT current_user()").first()[0]

    def _record(self, event: dict) -> None:
        self._append(self.cfg.table("ops", "ops_approval_audit"), [{**event, "event_at": _now()}])

    def _events(self, column: str, value: str) -> list[dict]:
        table = self.spark.table(self.cfg.table("ops", "ops_approval_audit"))
        return [r.asDict() for r in table.where(F.col(column) == value).collect()]

    def request_recovery(self, batch_id: str, reason: str, actor: str = "") -> str:
        """One open request per batch: repeating the request returns the open one."""
        if not reason.strip():
            raise approvals.ApprovalError("a reason is required")
        summary = self._rows(self.cfg.table("gold", "gold_batch_quality_summary"), check_batch_id(batch_id))
        if not summary or summary[0]["status"] != gold.HELD:
            raise approvals.ApprovalError(f"{batch_id} is not HELD; nothing to recover")
        pending = approvals.open_request(self._events("batch_id", batch_id))
        if pending:
            return pending
        approval_id = f"APR-{uuid.uuid4().hex[:10]}"
        self._record({"approval_id": approval_id, "event_seq": 1, "incident_id": f"INC-{batch_id}",
                      "batch_id": batch_id, "requested_action": approvals.ACTION, "state": "REQUESTED",
                      "actor": actor or self._current_user(), "reason": reason.strip()[:500],
                      "execution_mode": "TEST"})
        return approval_id

    def _approval(self, approval_id: str) -> dict:
        return approvals.latest(self._events("approval_id", approval_id), approval_id)

    def decide_recovery(self, approval_id: str, approve: bool, actor: str = "", reason: str = "",
                        approvers: tuple[str, ...] = ()) -> dict:
        actor = actor or self._current_user()
        approvals.authorize(actor, approvers)
        event = approvals.next_event(self._approval(approval_id), "APPROVED" if approve else "REJECTED", actor)
        event["reason"] = reason.strip()[:500] or event.get("reason")
        self._record(event)
        return event

    def execute_recovery(self, approval_id: str, actor: str = "", approvers: tuple[str, ...] = ()) -> dict:
        actor = actor or self._current_user()
        approvals.authorize(actor, approvers)
        event = approvals.next_event(self._approval(approval_id), "EXECUTED", actor)
        batch_id = check_batch_id(event["batch_id"])
        before = self._rows(self.cfg.table("gold", "gold_batch_quality_summary"), batch_id)[0]
        result = self.publish_gold(batch_id, approved=True)
        self._record({**event, "execution_result": json.dumps(result)})
        self.score_and_summarize(batch_id)
        self._append(self.cfg.table("ops", "ops_reprocessing_history"), [{
            "approval_id": approval_id, "batch_id": batch_id, "run_id": self.run_id,
            "published_before": before["records_published"], "published_after": result["published"],
            "status_before": before["status"], "status_after": result["status"], "executed_at": _now()}])
        incidents = self.cfg.table("ops", "ops_incidents")
        self.spark.sql(f"UPDATE {incidents} SET status = 'RECOVERED_TEST_MODE', updated_at = current_timestamp() "
                       f"WHERE incident_id = 'INC-{batch_id}'")
        return result
