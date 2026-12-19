"""Bronze -> validated, masked Silver + quarantine + rule results. Pure DataFrame transforms.

Silver valid tables hold test IDs only. Invalid rows keep their raw payload in quarantine.
"""
from __future__ import annotations

from functools import reduce

from pyspark.sql import Column, DataFrame, Window, functions as F

from .config import Config
from .masking import synthetic_person, test_id

LATE = "PAYMENT_ARRIVED_LATE"
NEW_COLUMN = "SCHEMA_NEW_COLUMN"
ENTITIES = ("customers", "subscriptions", "payments")
CONTRACT = {
    "customers": (["customer_id", "customer_name", "phone", "email", "city", "created_at"], ["city"], []),
    "subscriptions": (["subscription_id", "customer_id", "plan_name", "monthly_amount", "status", "start_date"], [], []),
    "payments": (["transaction_id", "customer_id", "subscription_id", "amount", "payment_status",
                  "payment_timestamp"], [], ["payment_mode"]),  # (base, optional, added later)
}
CITIES = ["Bengaluru", "Chennai", "Hyderabad", "Kochi", "Mysuru", "Pune"]


def _parsed(bronze: DataFrame, entity: str) -> DataFrame:
    base, _, added = CONTRACT[entity]
    df = bronze.withColumn("_f", F.from_json("fields_json", "map<string,string>"))
    for name in base + added:
        value = F.trim(F.col("_f").getItem(name))
        df = df.withColumn(name, F.when(value != "", value))
    return df


def _contract_rules(entity: str) -> list[tuple[str, Column]]:
    base, optional, added = CONTRACT[entity]
    ok = F.col("parse_status") == "OK"
    keys = F.map_keys("_f")
    missing = reduce(lambda a, b: a | b, [~F.array_contains(keys, n) for n in base if n not in optional])
    unknown = F.size(F.array_except(keys, F.array(*[F.lit(n) for n in base + added]))) > 0
    rules = [("PARSE_ERROR", ~ok), ("SCHEMA_MISSING_COLUMN", ok & missing), ("SCHEMA_UNKNOWN_COLUMN", ok & unknown)]
    required = [n for n in base if n not in optional]
    rules += [(f"{n.upper()}_REQUIRED", ok & F.col(n).isNull()) for n in required]
    return rules


def _bad_format(raw: str, typed: str) -> Column:
    return F.col(raw).isNotNull() & F.col(typed).isNull()


def _unaccepted(name: str, accepted: list[str]) -> Column:
    return F.col(name).isNotNull() & ~F.col(name).isin(accepted)


def _with_reasons(df: DataFrame, rules: list[tuple[str, Column]]) -> DataFrame:
    return df.withColumn("reason_codes", F.array_compact(F.array(*[F.when(c, F.lit(code)) for code, c in rules])))


def _add_reason(df: DataFrame, condition: Column, code: str) -> DataFrame:
    return df.withColumn("reason_codes", F.when(condition, F.array_union("reason_codes", F.array(F.lit(code))))
                         .otherwise(F.col("reason_codes")))


def _reference(df: DataFrame, key: str, known: DataFrame, code: str) -> DataFrame:
    flag = f"_has_{key}"
    df = df.join(known.select(key).distinct().withColumn(flag, F.lit(True)), key, "left")
    return _add_reason(df, F.col(key).isNotNull() & F.col(flag).isNull(), code).drop(flag)


def _deduplicate(df: DataFrame, key: str, prior: DataFrame | None, code: str) -> DataFrame:
    """One winner per key: rows with no other error first, then latest event, ingestion, line."""
    order = Window.partitionBy(key).orderBy(
        (F.size(F.array_except("reason_codes", F.array(F.lit(LATE)))) > 0).asc(),
        F.col("_event_at").desc_nulls_last(), F.col("ingestion_timestamp").desc(), F.col("line_number").desc())
    df = df.withColumn("_rank", F.row_number().over(order))
    df = _add_reason(df, F.col(key).isNotNull() & (F.col("_rank") > 1), code).drop("_rank")
    if prior is not None:  # also reject keys already accepted in an earlier batch
        df = _reference_absent(df, key, prior, code)
    return df


def _reference_absent(df: DataFrame, key: str, known: DataFrame, code: str) -> DataFrame:
    df = df.join(known.select(key).distinct().withColumn("_seen", F.lit(True)), key, "left")
    return _add_reason(df, F.col("_seen").isNotNull(), code).drop("_seen")


def _valid(df: DataFrame) -> DataFrame:
    return df.where(F.size(F.array_except("reason_codes", F.array(F.lit(LATE)))) == 0)


def _union(current: DataFrame, prior: DataFrame | None, column: str) -> DataFrame:
    return current.select(column) if prior is None else current.select(column).unionByName(prior.select(column))


def _quarantine(df: DataFrame, entity: str, record_id: str, cfg: Config) -> DataFrame:
    return df.where(F.size(F.array_except("reason_codes", F.array(F.lit(LATE)))) > 0).select(
        "batch_id", "source_file", F.col(record_id).alias("source_record_id"),
        F.lit(entity).alias("entity_name"), "line_number", "raw_payload", "reason_codes",
        F.current_timestamp().alias("quarantined_at"), F.lit(cfg.rule_version).alias("rule_version"))


def _severity(code: Column, cfg: Config) -> Column:
    return (F.when(code.isin(list(cfg.critical_rules)), "CRITICAL")
            .when((code == LATE) | (code == NEW_COLUMN) | code.startswith("DUPLICATE_"), "WARNING")
            .otherwise("ERROR"))


def _results(evaluated: dict[str, DataFrame], cfg: Config) -> DataFrame:
    frames = []
    for entity, df in evaluated.items():
        total = df.groupBy("batch_id").agg(F.count("*").alias("total_count"))
        codes = df.select("batch_id", F.explode("reason_codes").alias("rule_code"))
        if entity == "payments":
            codes = codes.unionByName(
                df.where(F.array_contains(F.map_keys("_f"), "payment_mode"))
                .select("batch_id", F.lit(NEW_COLUMN).alias("rule_code")))
        counts = codes.groupBy("batch_id", "rule_code").agg(F.count("*").alias("failed_count"))
        frames.append(counts.join(total, "batch_id").withColumn("entity_name", F.lit(entity)))
    union = reduce(DataFrame.unionByName, frames)
    return union.select(
        F.concat_ws("-", F.lit("QR"), "batch_id", "entity_name", "rule_code").alias("result_id"),
        "batch_id", "entity_name", "rule_code", _severity(F.col("rule_code"), cfg).alias("severity"),
        "failed_count", "total_count", F.lit(cfg.rule_version).alias("rule_version"))


def transform(bronze: dict[str, DataFrame], prior: dict[str, DataFrame], cfg: Config, key: bytes) -> dict[str, DataFrame]:
    """bronze: this batch per entity. prior: valid Silver rows of earlier batches (may be empty)."""
    lineage = ["batch_id", "source_file", "line_number", "record_hash", "ingestion_timestamp"]

    c = _parsed(bronze["customers"], "customers")
    c = c.withColumn("_event_at", F.try_to_timestamp("created_at"))
    c = c.withColumn("test_customer_id", test_id("TC-", "customer", F.col("customer_id"), key))
    c = _with_reasons(c, _contract_rules("customers") + [
        ("PHONE_FORMAT", F.col("phone").isNotNull() & ~F.col("phone").rlike(r"^\d{10}$")),
        ("EMAIL_FORMAT", F.col("email").isNotNull() & ~F.col("email").rlike(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")),
        ("CREATED_AT_FORMAT", _bad_format("created_at", "_event_at"))])
    c = _deduplicate(c, "test_customer_id", prior.get("customers"), "DUPLICATE_CUSTOMER")
    customers = _valid(c).select(
        *lineage, "test_customer_id", *synthetic_person(F.col("test_customer_id")),
        F.when(F.col("city").isin(CITIES), F.col("city")).alias("city"), F.col("_event_at").alias("created_at"))
    known_customers = _union(customers, prior.get("customers"), "test_customer_id")

    s = _parsed(bronze["subscriptions"], "subscriptions")
    s = (s.withColumn("_amount", F.expr("try_cast(monthly_amount as decimal(10,2))"))
          .withColumn("_event_at", F.try_to_timestamp("start_date"))
          .withColumn("test_subscription_id", test_id("TS-", "subscription", F.col("subscription_id"), key))
          .withColumn("test_customer_id", test_id("TC-", "customer", F.col("customer_id"), key)))
    s = _with_reasons(s, _contract_rules("subscriptions") + [
        ("PLAN_NAME_ACCEPTED", _unaccepted("plan_name", ["PREPAID_299", "POSTPAID_499", "5G_699"])),
        ("STATUS_ACCEPTED", _unaccepted("status", ["ACTIVE", "SUSPENDED", "CANCELLED"])),
        ("SUBSCRIPTION_AMOUNT_FORMAT", _bad_format("monthly_amount", "_amount")),
        ("SUBSCRIPTION_AMOUNT_POSITIVE", F.col("_amount") <= 0),
        ("START_DATE_FORMAT", _bad_format("start_date", "_event_at"))])
    s = _reference(s, "test_customer_id", known_customers, "CUSTOMER_REFERENCE_EXISTS")
    s = _deduplicate(s, "test_subscription_id", prior.get("subscriptions"), "DUPLICATE_SUBSCRIPTION")
    subscriptions = _valid(s).select(
        *lineage, "test_subscription_id", "test_customer_id", "plan_name",
        F.col("_amount").alias("monthly_amount"), "status", F.to_date("_event_at").alias("start_date"))
    known_subscriptions = _union(subscriptions, prior.get("subscriptions"), "test_subscription_id")

    p = _parsed(bronze["payments"], "payments")
    p = (p.withColumn("_amount", F.expr("try_cast(amount as decimal(10,2))"))
          .withColumn("_event_at", F.try_to_timestamp("payment_timestamp"))
          .withColumn("test_transaction_id", test_id("TT-", "transaction", F.col("transaction_id"), key))
          .withColumn("test_subscription_id", test_id("TS-", "subscription", F.col("subscription_id"), key))
          .withColumn("test_customer_id", test_id("TC-", "customer", F.col("customer_id"), key)))
    lateness = F.col("ingestion_timestamp").cast("long") - F.col("_event_at").cast("long")
    p = _with_reasons(p, _contract_rules("payments") + [
        ("PAYMENT_AMOUNT_FORMAT", _bad_format("amount", "_amount")),
        ("PAYMENT_AMOUNT_POSITIVE", F.col("_amount") <= 0),
        ("PAYMENT_STATUS_ACCEPTED", _unaccepted("payment_status", ["SUCCESS", "FAILED", "PENDING"])),
        ("PAYMENT_MODE_ACCEPTED", _unaccepted("payment_mode", ["UPI", "CARD", "NETBANKING", "WALLET"])),
        ("PAYMENT_TIMESTAMP_FORMAT", _bad_format("payment_timestamp", "_event_at")),
        (LATE, lateness > cfg.late_arrival_threshold_hours * 3600)])
    p = _reference(p, "test_customer_id", known_customers, "CUSTOMER_REFERENCE_EXISTS")
    p = _reference(p, "test_subscription_id", known_subscriptions, "SUBSCRIPTION_REFERENCE_EXISTS")
    p = _deduplicate(p, "test_transaction_id", prior.get("payments"), "DUPLICATE_TRANSACTION")
    payments = _valid(p).select(
        *lineage, "test_transaction_id", "test_customer_id", "test_subscription_id",
        F.col("_amount").alias("amount"), "payment_status", F.col("_event_at").alias("payment_timestamp"),
        "payment_mode", F.array_contains("reason_codes", LATE).alias("is_late"))

    quarantine = reduce(DataFrame.unionByName, [
        _quarantine(c, "customers", "test_customer_id", cfg),
        _quarantine(s, "subscriptions", "test_subscription_id", cfg),
        _quarantine(p, "payments", "test_transaction_id", cfg)])
    return {
        "customers": customers, "subscriptions": subscriptions, "payments": payments,
        "quarantine": quarantine,
        "quality_results": _results({"customers": c, "subscriptions": s, "payments": p}, cfg),
    }
