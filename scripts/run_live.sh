#!/usr/bin/env bash
# Live mode: dashboard + os-ken controller + Mininet, all inside WSL2.
#   bash scripts/run_live.sh                      # kernel datapath, full rates, Mininet CLI
#   SCALE=0.2 bash scripts/run_live.sh            # lighter traffic for slow laptops
#   USERSPACE=1 bash scripts/run_live.sh          # if the openvswitch kernel module is missing
#   PORT=8001 NOCLI=1 bash scripts/run_live.sh    # other port, no interactive CLI
# Then open http://localhost:8000 (or your PORT) in the Windows browser.
set -euo pipefail
cd "$(dirname "$0")/.."
. .venv-linux/bin/activate

SCALE="${SCALE:-1.0}"
PORT="${PORT:-8000}"
EXTRA=()
[ "${USERSPACE:-0}" = "1" ] && EXTRA+=(--userspace)
[ "${NOCLI:-0}" = "1" ] && EXTRA+=(--no-cli)

sudo service openvswitch-switch start >/dev/null 2>&1 || true
sudo mn -c >/dev/null 2>&1 || true

DRNA_SOURCE=live python -m uvicorn dashboard.server:app --host 0.0.0.0 --port "$PORT" > /tmp/drna_dashboard.log 2>&1 &
DASH=$!
DRNA_DASHBOARD="http://127.0.0.1:$PORT" DRNA_SCALE="$SCALE" \
  python controller/run_controller.py --port 6653 > /tmp/drna_controller.log 2>&1 &
CTRL=$!
trap 'kill $DASH $CTRL 2>/dev/null; sudo mn -c >/dev/null 2>&1' EXIT

sleep 3
echo "Dashboard  http://localhost:$PORT   (logs: /tmp/drna_dashboard.log, /tmp/drna_controller.log)"
sudo python3 mininet/disaster_topo.py --scale "$SCALE" "${EXTRA[@]}"
