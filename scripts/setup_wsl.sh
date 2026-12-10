#!/usr/bin/env bash
# One-time setup for live mode inside WSL2 Ubuntu 22.04 / 24.04.
#   bash scripts/setup_wsl.sh
set -euo pipefail
cd "$(dirname "$0")/.."

sudo apt-get update
sudo apt-get install -y mininet openvswitch-switch iperf python3-venv python3-pip
sudo service openvswitch-switch start || true

python3 -m venv .venv-linux
. .venv-linux/bin/activate
pip install -q -r requirements.txt -r requirements-live.txt

# Mininet itself runs as root with the system python, which needs networkx too
sudo apt-get install -y python3-networkx

echo
echo "Setup done. Start live mode with:  bash scripts/run_live.sh"
if ! lsmod | grep -q openvswitch; then
  echo "Note: the openvswitch kernel module is not loaded. If Mininet fails to start,"
  echo "run live mode with the userspace datapath:  USERSPACE=1 SCALE=0.1 bash scripts/run_live.sh"
fi
