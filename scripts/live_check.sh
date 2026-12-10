#!/usr/bin/env bash
# Quick health check of a running live mode: controller log, flows and their measured rates.
#   bash scripts/live_check.sh [port]
PORT="${1:-8000}"
echo "== controller log"; tail -n 15 /tmp/drna_controller.log
echo "== live state"
curl -s "localhost:$PORT/api/state" | python3 -c '
import sys, json
s = json.load(sys.stdin)
print(s["source"], "scenario:", s.get("scenario"), "warning:", s.get("warning"))
print({k: s["kpis"][k] for k in ("critical_delivery", "flows_ok", "links_down", "mean_recovery_ms")})
for f in s["flows"]:
    print("  %-24s %6.2f / %5.1f Mbps  %-10s %s" % (f["name"], f["rate"], f["demand"], f["status"], " ".join(f["path"])))
for e in s["events"][:8]:
    print("  %7.2fs %s" % (e["t"], e["text"]))
'
