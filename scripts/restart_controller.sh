#!/usr/bin/env bash
# Restart only the controller while Mininet keeps running (handy after editing the controller).
#   bash scripts/restart_controller.sh [dashboard_port] [scale]
cd "$(dirname "$0")/.."
PORT="${1:-8000}"; SCALE="${2:-1.0}"
pgrep -f "controller/run_controller.py" | xargs -r kill
sleep 1
DRNA_DASHBOARD="http://127.0.0.1:$PORT" DRNA_SCALE="$SCALE" \
  setsid nohup .venv-linux/bin/python controller/run_controller.py --port 6653 > /tmp/drna_controller.log 2>&1 < /dev/null &
sleep 1
echo "controller restarted: $(pgrep -f controller/run_controller.py | head -1)"
