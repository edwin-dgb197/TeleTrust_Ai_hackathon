"""Data access for the app. Reads masked views only; every action goes through the recovery job."""
from __future__ import annotations

import json
import re

_BATCH = re.compile(r"^BATCH-\d{3}$")
_NAME = re.compile(r"^[A-Za-z_]\w*$")
ACTIONS = ("request", "approve", "reject", "execute")
VIEWS = {
    "batches": "v_batch_overview", "incidents": "v_incidents", "violations": "v_rule_violations",
    "risk": "v_risk_components", "evidence": "v_masked_evidence", "approvals": "v_approvals",
    "runs": "v_run_history",
}


class Backend:
    def __init__(self, client, warehouse_id: str, catalog: str, job_id: int, schema: str = "telecom_ops"):
        if not (_NAME.match(catalog) and _NAME.match(schema)):
            raise ValueError("catalog and schema must be plain identifiers")
        self.client, self.warehouse_id, self.job_id = client, warehouse_id, int(job_id)
        self.prefix = f"{catalog}.{schema}"

    def read(self, name: str, batch_id: str | None = None, limit: int = 200) -> list[dict]:
        sql, params = f"SELECT * FROM {self.prefix}.{VIEWS[name]}", []
        if batch_id is not None:
            from databricks.sdk.service.sql import StatementParameterListItem

            sql += " WHERE batch_id = :batch_id"
            params = [StatementParameterListItem(name="batch_id", value=self._batch(batch_id))]
        response = self.client.statement_execution.execute_statement(
            warehouse_id=self.warehouse_id, statement=f"{sql} LIMIT {int(limit)}", parameters=params,
            wait_timeout="50s")
        state = response.status.state.value
        if state != "SUCCEEDED":
            detail = response.status.error.message if response.status.error else state
            raise RuntimeError(f"query {name} did not succeed: {detail}")
        columns = [c.name for c in response.manifest.schema.columns]
        return [dict(zip(columns, row)) for row in (response.result.data_array or [])]

    @staticmethod
    def _batch(batch_id: str) -> str:
        if not _BATCH.match(batch_id or ""):
            raise ValueError("invalid batch id")
        return batch_id

    def act(self, action: str, actor: str, batch_id: str, approval_id: str = "", reason: str = "") -> dict:
        """Run one action and wait. The job re-validates state and approver."""
        if action not in ACTIONS:
            raise ValueError("unknown action")
        if not actor:
            raise PermissionError("no authenticated user; actions are disabled")
        waiter = self.client.jobs.run_now(job_id=self.job_id, job_parameters={
            "action": action, "actor": actor, "batch_id": self._batch(batch_id),
            "approval_id": approval_id, "reason": reason[:500]})
        try:
            run = waiter.result()
        except Exception:
            run = self.client.jobs.get_run(waiter.run_id)
        output = self.client.jobs.get_run_output(run.tasks[0].run_id)
        if output.error:
            raise RuntimeError(output.error.split("\n")[0][:300])
        return json.loads(output.notebook_output.result)


def open_approval(events: list[dict]) -> dict | None:
    """The request still awaiting a decision or execution, if any."""
    pending = [e for e in events if str(e["is_latest"]).lower() == "true" and e["state"] in ("REQUESTED", "APPROVED")]
    return max(pending, key=lambda e: e["event_at"]) if pending else None
