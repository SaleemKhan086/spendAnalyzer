#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source venv/bin/activate
export PYTHONPATH=.
exec uvicorn web.api.main:app --reload --host localhost --port 8000
