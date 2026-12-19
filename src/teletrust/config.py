"""Typed, validated configuration. YAML values may reference ${ENV_VARS}."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_BATCH_ID = re.compile(r"^BATCH-\d{3}$")


class ConfigError(ValueError):
    pass


def check_batch_id(batch_id: str) -> str:
    """Batch IDs reach SQL predicates and file paths, so they are strictly validated."""
    if not _BATCH_ID.match(batch_id or ""):
        raise ConfigError(f"batch_id must look like BATCH-001, got {batch_id!r}")
    return batch_id


@dataclass(frozen=True)
class Config:
    environment: str
    catalog: str
    schema_bronze: str
    schema_silver: str
    schema_gold: str
    schema_ops: str
    volume_name: str
    random_seed: int
    customers: int
    subscriptions: int
    payments: int
    late_arrival_threshold_hours: int
    rule_version: str
    critical_rules: tuple[str, ...]
    weights: dict = field(default_factory=dict)
    low_max: int = 19
    medium_max: int = 49
    secret_scope: str = "teletrust"
    secret_key: str = "hmac_key"
    ai_endpoint: str = ""
    prompt_version: str = "1.0"

    def __post_init__(self):
        for name in ("catalog", "schema_bronze", "schema_silver", "schema_gold", "schema_ops", "volume_name"):
            if not _IDENTIFIER.match(getattr(self, name) or ""):
                raise ConfigError(f"'{name}' is missing or not a plain identifier: {getattr(self, name)!r}")
        if min(self.customers, self.subscriptions, self.payments) < 10:
            raise ConfigError("customers, subscriptions and payments must each be at least 10")
        if self.subscriptions > self.customers:
            raise ConfigError("subscriptions must not exceed customers (one per customer)")

    def table(self, layer: str, name: str) -> str:
        return f"{self.catalog}.{getattr(self, 'schema_' + layer)}.{name}"

    def landing_path(self, batch_id: str) -> str:
        return f"/Volumes/{self.catalog}/{self.schema_bronze}/{self.volume_name}/{check_batch_id(batch_id)}"


def _read_yaml(path: Path) -> dict:
    # Unset variables expand to "" so validation reports the missing setting.
    text = re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), path.read_text("utf-8"))
    return yaml.safe_load(text) or {}


def load_config(config_dir: str | Path, environment: str = "dev", **overrides) -> Config:
    config_dir = Path(config_dir)
    env = _read_yaml(config_dir / f"{environment}.yml")
    rules = _read_yaml(config_dir / "quality_rules.yml")
    db, data = env.get("databricks", {}), env.get("data", {})
    anomaly, ai, privacy = env.get("anomaly", {}), env.get("ai", {}), env.get("privacy", {})
    values = {
        "environment": environment,
        "catalog": db.get("catalog") or "",
        **{k: db.get(k, d) for k, d in (
            ("schema_bronze", "telecom_bronze"), ("schema_silver", "telecom_silver"),
            ("schema_gold", "telecom_gold"), ("schema_ops", "telecom_ops"),
            ("volume_name", "telecom_landing"))},
        "random_seed": data.get("random_seed", 42),
        "customers": data.get("customers", 500),
        "subscriptions": data.get("subscriptions", 500),
        "payments": data.get("payments", 1000),
        "late_arrival_threshold_hours": data.get("late_arrival_threshold_hours", 24),
        "rule_version": str(rules.get("rule_version", "1.0")),
        "critical_rules": tuple(rules.get("critical_rules", ())),
        "weights": anomaly.get("weights", {}),
        "low_max": anomaly.get("low_max", 19),
        "medium_max": anomaly.get("medium_max", 49),
        "secret_scope": privacy.get("secret_scope", "teletrust"),
        "secret_key": privacy.get("secret_key", "hmac_key"),
        "ai_endpoint": ai.get("endpoint_name") or "",
        "prompt_version": str(ai.get("prompt_version", "1.0")),
    }
    values.update({k: v for k, v in overrides.items() if v not in (None, "")})
    return Config(**values)
