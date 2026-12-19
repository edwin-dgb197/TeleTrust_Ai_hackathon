"""Run one recovery action through the teletrust_recovery job and print its result.

python scripts/recovery.py --profile P --job-id N request --batch BATCH-004 --reason "..."
python scripts/recovery.py --profile P --job-id N approve|reject|execute --approval-id APR-...
"""
import argparse

from databricks.sdk import WorkspaceClient


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["request", "approve", "reject", "execute"])
    ap.add_argument("--profile", required=True)
    ap.add_argument("--job-id", type=int, required=True)
    ap.add_argument("--batch", default="BATCH-001")
    ap.add_argument("--approval-id", default="")
    ap.add_argument("--reason", default="")
    ap.add_argument("--actor", default="", help="test hook; defaults to the signed-in user")
    args = ap.parse_args()

    client = WorkspaceClient(profile=args.profile)
    params = {"action": args.action, "batch_id": args.batch, "approval_id": args.approval_id,
              "reason": args.reason, "actor": args.actor or client.current_user.me().user_name}
    waiter = client.jobs.run_now(job_id=args.job_id, job_parameters=params)
    try:
        run = waiter.result()
    except Exception:
        run = client.jobs.get_run(waiter.run_id)
    output = client.jobs.get_run_output(run.tasks[0].run_id)
    if output.error:
        print(f"{args.action}: FAILED (run {run.run_id}): {output.error[:200]}")
        raise SystemExit(1)
    print(f"{args.action}: {output.notebook_output.result} (run {run.run_id})")


if __name__ == "__main__":
    main()
