#!/usr/bin/env python3
"""Start the resilient controller on os-ken (or Ryu) without osken-manager.

os-ken 5.x ships only the library, not the `osken-manager` command, so this
does what the manager did: patch eventlet, read the OpenFlow listen port,
load the OpenFlow handler plus our app, and run them.

    python controller/run_controller.py [--port 6653]
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    from os_ken import cfg
    from os_ken.base import app_manager
    from os_ken.lib import hub
    PKG = "os_ken"
except ImportError:
    from ryu import cfg
    from ryu.base import app_manager
    from ryu.lib import hub
    PKG = "ryu"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=6653, help="OpenFlow listen port")
    args = ap.parse_args()
    if hasattr(hub, "patch"):          # eventlet-based Ryu / older os-ken; os-ken 5 uses threads
        hub.patch(thread=False)
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg.CONF(args=["--ofp-tcp-listen-port", str(args.port)], project=PKG)
    mgr = app_manager.AppManager.get_instance()
    mgr.load_apps([PKG + ".controller.ofp_handler", "controller.resilient_controller"])
    services = mgr.instantiate_apps(**mgr.create_contexts())
    try:
        hub.joinall(services)
    finally:
        mgr.close()


if __name__ == "__main__":
    main()
