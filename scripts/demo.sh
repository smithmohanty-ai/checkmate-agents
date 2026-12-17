#!/bin/sh
# Phase 1 demo for screen recording. Runs from a clean state on recorded replies.
# Press Enter to move to each step.
set -e
cd "$(git rev-parse --show-toplevel)"
rm -rf .checkmate runs

step() {
  printf '\n\033[1;36m$ %s\033[0m' "$*"
  read -r _
  "$@" || true
}

step uv run checkmate run examples/fernhill-onboarding
step uv run checkmate review run-0001 --approve
step uv run checkmate status run-0001

printf '\n\033[1;36m# Someone edits one line of the approved scope after sign-off\033[0m'
read -r _
python3 - <<'EOF'
from pathlib import Path
p = Path("runs/run-0001/packet/scope.json")
p.write_text(p.read_text().replace("expiring in 29 days", "expiring in 45 days", 1))
print("  changed AC-05: 'expiring in 29 days' -> 'expiring in 45 days'")
EOF

step uv run checkmate status run-0001
step uv run checkmate release run-0001
step uv run checkmate verify
