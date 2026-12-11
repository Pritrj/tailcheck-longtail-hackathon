#!/usr/bin/env bash
# Usage: ./run.sh BONK   (or a mint address)
set -euo pipefail
[ -f .env ] && set -a && . ./.env && set +a
python3 -m tailcheck "${1:-BONK}" --days 30 --out reports
