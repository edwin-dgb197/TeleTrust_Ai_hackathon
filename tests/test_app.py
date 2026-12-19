"""Console pages against a fake backend: actions follow state, filters filter, nothing runs without a user."""
import sys
from pathlib import Path

import pytest

APP_DIR = str(Path(__file__).parents[1] / "app")
sys.path.insert(0, APP_DIR)
pytest.importorskip("streamlit")

import model as m  # noqa: E402
from backend import Backend, open_approval  # noqa: E402


def _script(app_dir, tests_dir, page, status, approval_state, actor):
    import os
    import sys

    sys.path[:0] = [app_dir, tests_dir]
    os.environ.pop("TELETRUST_LOCAL_ACTOR", None)
    from app_fakes import data

    import app

    app.render(None, page, app.Context(data(status, approval_state), actor), "now")


def _run(page, status="HELD", approval_state="", actor="u@example.test"):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_script, args=(APP_DIR, str(Path(__file__).parent), page, status, approval_state,
                                             actor))
    at.run(timeout=60)
    assert not at.exception, at.exception
    return at


ACTIONS = {"Request recovery", "Approve", "Reject", "Execute recovery"}


def _actions(at):
    return [b.label for b in at.button if b.label in ACTIONS]


@pytest.mark.parametrize("page", ["overview", "incidents", "quality", "runs", "recovery", "audit", "lineage", "about"])
def test_every_page_renders(page):
    _run(page)


def test_pages_handle_no_data():
    for page in ("overview", "incidents", "quality", "runs", "recovery", "audit", "lineage"):
        _run(page, status="EMPTY")


@pytest.mark.parametrize("status,state,buttons", [
    ("HELD", "", ["Request recovery"]),
    ("HELD", "REQUESTED", ["Approve", "Reject"]),
    ("HELD", "APPROVED", ["Execute recovery"]),
    ("HELD", "REJECTED", ["Request recovery"]),
    ("PUBLISHED", "", []),
])
def test_buttons_follow_approval_state(status, state, buttons):
    assert _actions(_run("recovery", status, state)) == buttons


def test_consequential_actions_need_confirmation():
    at = _run("recovery", "HELD", "APPROVED")
    button = next(b for b in at.button if b.label == "Execute recovery")
    assert button.disabled
    at.checkbox[0].check().run(timeout=60)
    assert not next(b for b in at.button if b.label == "Execute recovery").disabled


def test_no_user_means_no_actions():
    assert _actions(_run("recovery", "HELD", "REQUESTED", actor="")) == []


def test_incident_search_filters_the_queue():
    at = _run("incidents")
    assert any(b.label == "INC-BATCH-004" for b in at.button)
    at.text_input(key="inc_search").input("nothing-like-this").run(timeout=60)
    assert not any(b.label == "INC-BATCH-004" for b in at.button)


def test_presentation_logic():
    from app_fakes import data

    d = data("HELD", "REJECTED")
    incident = d["incidents"][0]
    assert m.primary_rule(incident) == "PAYMENT_AMOUNT_FORMAT"  # duplicates are warnings
    assert m.filter_incidents(d["incidents"], rules=["DUPLICATE_TRANSACTION"]) == [incident]
    assert m.filter_incidents(d["incidents"], since="2030-01-01") == []
    request = m.requests(d["approvals"])[0]
    assert request["state"] == "REJECTED" and request["executions"] == 0
    assert m.rule_field("CUSTOMER_REFERENCE_EXISTS") == "customer_id"
    jobs = m.job_runs(d["runs"])
    assert jobs[0]["outcome"] == "Held for data quality" and jobs[0]["retried"]
    assert [r["action"] for r in m.audit_rows(d["approvals"], d["runs"])].count("Retry") == 1


def test_backend_guards():
    backend = Backend(None, "w", "cat", 1)
    with pytest.raises(PermissionError):
        backend.act("approve", "", "BATCH-004")
    with pytest.raises(ValueError):
        backend.act("drop", "u", "BATCH-004")
    with pytest.raises(ValueError):
        backend.read("batches", "x' OR 1=1")
    assert open_approval([{"is_latest": "true", "state": "REJECTED", "event_at": "1"}]) is None


def test_result_stays_visible_after_execution():
    at = _run("recovery", "PUBLISHED_VALID_ONLY_APPROVED", "EXECUTED")
    at.session_state["last_recovery_batch"] = "BATCH-004"
    at.run(timeout=60)
    assert at.selectbox(key="rec_batch-BATCH-004").value == "BATCH-004"
    assert any("Still quarantined" in md.value for md in at.markdown)
