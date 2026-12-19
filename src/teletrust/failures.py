"""One error taxonomy. Only TECHNICAL_TRANSIENT is retried, and only a bounded number of times."""
from __future__ import annotations

import re
import time

SOURCE_DATA_ERROR = "SOURCE_DATA_ERROR"
SCHEMA_ERROR = "SCHEMA_ERROR"
TECHNICAL_TRANSIENT = "TECHNICAL_TRANSIENT"
DEPENDENCY_ERROR = "DEPENDENCY_ERROR"
UNKNOWN_ERROR = "UNKNOWN_ERROR"
MAX_ATTEMPTS = 3


class DependencyError(RuntimeError):
    """A prerequisite (input, prior stage, service) is missing."""


class SourceDataError(ValueError):
    """The landed files themselves are wrong."""


# Order matters: deterministic causes are matched before anything that would allow a retry.
_PATTERNS = (
    (SOURCE_DATA_ERROR, r"checksum mismatch|ingested from different files|already landed"),
    (SCHEMA_ERROR, r"DELTA_SCHEMA|DELTA_METADATA|schema mismatch|UNRESOLVED_COLUMN|CAST_INVALID|DATATYPE_MISMATCH"),
    (DEPENDENCY_ERROR, r"has not been ingested|TABLE_OR_VIEW_NOT_FOUND|SCHEMA_NOT_FOUND|PATH_NOT_FOUND"),
    (TECHNICAL_TRANSIENT, r"\b429\b|\b502\b|\b503\b|temporarily.?unavailable|too many requests|timed? ?out|"
                          r"connection (reset|refused|aborted)|Concurrent(Append|Modification|Transaction)"),
)


def classify(exc: BaseException) -> str:
    if isinstance(exc, DependencyError):
        return DEPENDENCY_ERROR
    if isinstance(exc, SourceDataError):
        return SOURCE_DATA_ERROR
    if isinstance(exc, FileNotFoundError):
        return DEPENDENCY_ERROR
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return TECHNICAL_TRANSIENT
    text = f"{type(exc).__name__}: {exc}"
    return next((cat for cat, rx in _PATTERNS if re.search(rx, text, re.IGNORECASE)), UNKNOWN_ERROR)


def retry_eligible(category: str, attempt: int) -> bool:
    return category == TECHNICAL_TRANSIENT and attempt < MAX_ATTEMPTS


def with_retry(call, sleep=time.sleep):
    """call(attempt) -> result. Exponential backoff: 5s, 10s."""
    attempt = 1
    while True:
        try:
            return call(attempt)
        except Exception as exc:
            if not retry_eligible(classify(exc), attempt):
                raise
            sleep(5 * 2 ** (attempt - 1))
            attempt += 1


def hold_category(results: list[dict]) -> str | None:
    """Why a batch is held: a contract break, or bad values."""
    critical = [r["rule_code"] for r in results if r["severity"] == "CRITICAL" and r["failed_count"]]
    if not critical:
        return None
    return SCHEMA_ERROR if any(c.startswith("SCHEMA_") for c in critical) else SOURCE_DATA_ERROR
