#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../web/frontend"
npm install
exec npm run dev
