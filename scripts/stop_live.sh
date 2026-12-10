#!/usr/bin/env bash
# Stop everything live mode started (dashboard, controller, Mininet, iperf) and clean up Mininet.
for pat in "mininet/disaster_topo.py" "controller/run_controller.py" "uvicorn dashboard.server" "iperf -u" "scripts/run_live.sh"; do
  pgrep -f -- "$pat" | grep -v "^$$\$" | xargs -r kill 2>/dev/null
done
sleep 1
mn -c >/dev/null 2>&1 || sudo mn -c >/dev/null 2>&1
echo "live mode stopped"
