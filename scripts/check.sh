#!/usr/bin/env bash
# Local quality gate: lint, tests, dashboard up to date, bundle validation.
# usage: PYTHON=<venv python> PROFILE=<cli profile> bash scripts/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-.venv/bin/python}"
export PYTHONDONTWRITEBYTECODE=1
uvx ruff@0.14.0 check --no-cache --line-length 120 --select E,F,W,B --ignore E501,B905,B023 src app tests scripts
"$PYTHON" -m pytest -q -p no:cacheprovider -W ignore::DeprecationWarning
"$PYTHON" scripts/build_dashboard.py >/dev/null
if [ -n "${PROFILE:-}" ]; then
  databricks bundle validate --strict -t dev --profile "$PROFILE"
fi
