#!/usr/bin/env bash
# Deploy canlinkd and cx5diag to the Arduino UNO Q and (re)start canlinkd as a
# systemd user service. ~/can-car/data (profile, captures) is never touched:
# bring it back with scripts/unoq-pull.sh.
# Usage: scripts/unoq-deploy.sh            (host: $UNOQ_HOST, default unoq)
set -euo pipefail
cd "$(dirname "$0")/.."

host=${UNOQ_HOST:-unoq}

rsync -a --delete --exclude __pycache__ unoq/canlinkd/ "$host:can-car/canlinkd/"
rsync -a --delete --exclude __pycache__ cx5diag/ "$host:can-car/cx5diag/"
rsync -a --delete unoq/bin/ "$host:can-car/bin/"
ssh "$host" 'mkdir -p ~/.config/systemd/user'
scp -q unoq/systemd/canlinkd.service "$host:.config/systemd/user/canlinkd.service"
ssh "$host" 'set -e
systemctl --user daemon-reload
systemctl --user enable --quiet canlinkd.service
systemctl --user restart --no-block canlinkd.service
sleep 3
systemctl --user --no-pager --lines=0 status canlinkd.service | head -3
~/can-car/canlinkd/canlink status'
