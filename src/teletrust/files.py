"""Turn source files into Bronze records without losing a line.

The raw line is preserved verbatim; a parse failure is recorded on the row, never dropped.
"""
from __future__ import annotations

import csv
import hashlib
import json

SOURCES = {
    "customers": ("customers.csv", "CSV", "synthetic_crm"),
    "subscriptions": ("subscriptions.json", "NDJSON", "synthetic_billing"),
    "payments": ("payments.csv", "CSV", "synthetic_payments"),
}


def _sha(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def parse_source(entity: str, text: str, batch_id: str, schema_version: str) -> list[dict]:
    file_name, source_format, system = SOURCES[entity]
    lines = text.splitlines()
    header = next(csv.reader(lines[:1]), []) if source_format == "CSV" else []
    start = 1 if source_format == "CSV" else 0
    records = []
    for number, line in enumerate(lines[start:], start=start + 1):
        fields, error = {}, None
        try:
            if source_format == "CSV":
                cells = next(csv.reader([line], strict=True), [])
                if len(cells) != len(header):
                    raise ValueError(f"expected {len(header)} columns, found {len(cells)}")
                fields = dict(zip(header, cells))
            else:
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError("line is not a JSON object")
                fields = {k: None if v is None else str(v) for k, v in value.items()}
        except (ValueError, csv.Error) as exc:
            error = str(exc)[:200]
        records.append({
            "batch_id": batch_id,
            "source_file": f"{batch_id}/{file_name}",
            "source_format": source_format,
            "source_system": system,
            "line_number": number,
            "schema_version": schema_version,
            "raw_payload": line,
            "fields_json": json.dumps(fields),
            "record_hash": _sha(line),
            # Stable across retries: the same line of the same file is the same event.
            "ingest_key": _sha(batch_id, file_name, str(number), line),
            "parse_status": "FAILED" if error else "OK",
            "parse_error": error,
            "event_timestamp": fields.get("payment_timestamp") or fields.get("created_at") or fields.get("start_date"),
        })
    return records
