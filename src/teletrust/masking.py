"""Keyed pseudonyms and synthetic personal fields, using only native Spark functions.

HMAC-SHA256 is built from sha2() so no Python UDF (and no plain unsalted hash) is needed.
Note: the padded key appears as a literal in Spark query plans. See docs/security-and-privacy.md.
"""
from __future__ import annotations

import hashlib

from pyspark.sql import Column, functions as F


def hmac_sha256(column: Column, key: bytes) -> Column:
    if len(key) < 16:
        raise ValueError("HMAC key must be at least 16 bytes")
    if len(key) > 64:
        key = hashlib.sha256(key).digest()
    key = key.ljust(64, b"\0")
    inner = F.unhex(F.sha2(F.concat(F.lit(bytearray(b ^ 0x36 for b in key)), column.cast("binary")), 256))
    return F.sha2(F.concat(F.lit(bytearray(b ^ 0x5C for b in key)), inner), 256)


def test_id(prefix: str, namespace: str, column: Column, key: bytes) -> Column:
    """Same source value and namespace give the same test ID in every table. Null stays null."""
    digest = hmac_sha256(F.concat(F.lit(namespace + "|"), column), key)
    return F.when(column.isNotNull(), F.concat(F.lit(prefix), F.substring(digest, 1, 20)))


def synthetic_person(test_customer_id: Column) -> list[Column]:
    """Replacement name, phone and email derived from the test ID, never from source fields."""
    tail = F.substring(test_customer_id, 4, 8)
    digits = F.lpad((F.conv(tail, 16, 10).cast("long") % 100000).cast("string"), 5, "0")
    return [
        F.concat(F.lit("Test Customer "), tail).alias("customer_name"),
        F.concat(F.lit("00000"), digits).alias("phone"),
        F.concat(F.lower(test_customer_id), F.lit("@example.test")).alias("email"),
    ]
