#!/usr/bin/env bash
# Bring the vehicle profile and captures from the UNO Q into data/ of the repository.
# Profiles are versioned; captures are gitignored (they can be large).
# Usage: scripts/unoq-pull.sh            (host: $UNOQ_HOST, default unoq)
set -euo pipefail
cd "$(dirname "$0")/.."
host=${UNOQ_HOST:-unoq}
mkdir -p data
rsync -av "$host:can-car/data/" data/
git status --short data/
