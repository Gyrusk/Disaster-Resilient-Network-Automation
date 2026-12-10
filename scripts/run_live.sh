#!/usr/bin/env bash
# Live mode: dashboard + os-ken controller + Mininet, all inside WSL2.
#   bash scripts/run_live.sh                 # kernel datapath, full rates
#   USERSPACE=1 SCALE=0.1 bash scripts/run_live.sh
# Then open http://localhost:8000 in the Windows browser.
set -euo pipefail
cd "$(dirname "$0")/.."
. .venv-linux/bin/activate

SCALE="${SCALE:-1.0}"
EXTRA=()
[ "${USERSPACE:-0}" = "1" ] && EXTRA+=(--userspace)

sudo service openvswitch-switch start >/dev/null 2>&1 || true
sudo mn -c >/dev/null 2>&1 || true

DRNA_SOURCE=live python -m uvicorn dashboard.server:app --host 0.0.0.0 --port 8000 > /tmp/drna_dashboard.log 2>&1 &
DASH=$!
DRNA_SCALE="$SCALE" osken-manager --ofp-tcp-listen-port 6653 controller/resilient_controller.py > /tmp/drna_controller.log 2>&1 &
CTRL=$!
trap 'kill $DASH $CTRL 2>/dev/null; sudo mn -c >/dev/null 2>&1' EXIT

sleep 3
echo "Dashboard  http://localhost:8000   (logs: /tmp/drna_dashboard.log, /tmp/drna_controller.log)"
sudo python3 mininet/disaster_topo.py --scale "$SCALE" "${EXTRA[@]}"
