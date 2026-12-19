"""Deterministic synthetic source files. No real people, numbers or domains.

Output depends only on (seed, counts, batch_id, as_of).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import random
from datetime import datetime, timedelta, timezone

from .config import Config, check_batch_id

FIRST = ["Asha", "Ravi", "Meera", "Kiran", "Nila", "Arjun", "Divya", "Farhan", "Leela", "Vikram"]
LAST = ["Testwala", "Sample", "Demo", "Mockson", "Fixture", "Placeholder"]
CITIES = ["Bengaluru", "Chennai", "Hyderabad", "Kochi", "Mysuru", "Pune"]
PLANS = {"PREPAID_299": "299.00", "POSTPAID_499": "499.00", "5G_699": "699.00"}
MODES = ["UPI", "CARD", "NETBANKING", "WALLET"]
CUSTOMER_COLS = ["customer_id", "customer_name", "phone", "email", "city", "created_at"]
PAYMENT_COLS = ["transaction_id", "customer_id", "subscription_id", "amount", "payment_status", "payment_timestamp"]
FAULT_SIZES = {"customers": 10, "subscriptions": 10, "payments": 40}


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _csv(columns: list[str], rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def generate_batch(cfg: Config, batch_id: str, as_of: datetime, inject_faults: bool = False) -> dict[str, str]:
    """Return {file_name: content}, including manifest.json."""
    number = int(check_batch_id(batch_id).split("-")[1])
    rng = random.Random(f"{cfg.random_seed}:{batch_id}")
    sizes = FAULT_SIZES if inject_faults else {
        "customers": cfg.customers, "subscriptions": cfg.subscriptions, "payments": cfg.payments}

    def customer(i: int) -> dict:
        cid = f"SRC-C{number:03d}{i:06d}"
        return {
            "customer_id": cid,
            "customer_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            # Real Indian mobile numbers start 6-9, so a 00000 prefix cannot be dialled.
            "phone": f"00000{rng.randrange(100000):05d}",
            "email": f"{cid.lower()}@example.test",
            "city": rng.choice(CITIES),
            "created_at": _iso(as_of - timedelta(days=rng.randrange(30, 900))),
        }

    customers = [customer(i) for i in range(sizes["customers"])]
    subscriptions = []
    for i, c in enumerate(customers[: sizes["subscriptions"]]):
        plan = rng.choice(list(PLANS))
        subscriptions.append({
            "subscription_id": f"SRC-S{number:03d}{i:06d}",
            "customer_id": c["customer_id"],
            "plan_name": plan,
            "monthly_amount": PLANS[plan],
            "status": rng.choices(["ACTIVE", "SUSPENDED", "CANCELLED"], [85, 10, 5])[0],
            "start_date": (as_of - timedelta(days=rng.randrange(30, 700))).date().isoformat(),
        })

    def payment(i: int) -> dict:
        sub = rng.choice(subscriptions)
        row = {
            "transaction_id": f"SRC-T{number:03d}{i:06d}",
            "customer_id": sub["customer_id"],
            "subscription_id": sub["subscription_id"],
            "amount": sub["monthly_amount"],
            "payment_status": rng.choices(["SUCCESS", "FAILED", "PENDING"], [92, 5, 3])[0],
            "payment_timestamp": _iso(as_of - timedelta(minutes=rng.randrange(1, 600))),
        }
        if inject_faults:  # later batches carry the new column
            row["payment_mode"] = rng.choice(MODES)
        return row

    payments = [payment(i) for i in range(sizes["payments"])]
    columns = PAYMENT_COLS + (["payment_mode"] if inject_faults else [])

    if inject_faults:
        for row in payments[0:6]:
            row["amount"] = "NOT_A_NUMBER"
        payments[6]["amount"] = "-10.00"
        payments[7]["customer_id"] = ""
        for offset, row in enumerate(payments[8:11]):
            row["customer_id"] = f"SRC-C99999999{offset}"
        for row in payments[11:17]:
            row["payment_timestamp"] = _iso(as_of - timedelta(days=5))
        payments += [dict(row) for row in payments[17:27]]  # duplicates
        nameless = customer(len(customers))  # extra row, so no dependants cascade
        nameless["customer_name"] = ""
        customers.append(nameless)

    files = {
        "customers.csv": _csv(CUSTOMER_COLS, customers),
        "subscriptions.json": "".join(json.dumps(s) + "\n" for s in subscriptions),
        "payments.csv": _csv(columns, payments),
    }
    files["manifest.json"] = json.dumps({
        "batch_id": batch_id,
        "data_label": "SYNTHETIC_TEST_DATA",
        "generated_at": _iso(as_of),
        "schema_version": "1.1" if inject_faults else "1.0",
        "fault_injection": inject_faults,
        "files": {
            name: {"records": count, "sha256": hashlib.sha256(files[name].encode()).hexdigest()}
            for name, count in (("customers.csv", len(customers)),
                                ("subscriptions.json", len(subscriptions)),
                                ("payments.csv", len(payments)))
        },
    }, indent=2)
    return files
