#!/usr/bin/env python3
"""Mininet topology, QoS queues, traffic and a disaster agent for live mode.

    sudo python3 mininet/disaster_topo.py [--scale 0.1] [--no-qos] [--userspace] [--no-traffic]

* Builds the wheel topology from core/topology.py with the exact OpenFlow port
  numbers the controller expects, and connects to a remote controller on
  127.0.0.1:6653 using OpenFlow 1.3.
* With QoS (default) every switch port gets an OVS linux-htb QoS with three
  queues (1 emergency, 2 standard, 3 best effort); the link rate is enforced
  by htb. With --no-qos, TCLink shapes bandwidth and adds propagation delay.
* Starts iperf UDP flows for every entry in core/traffic.FLOWS, DSCP-marked.
* Runs an HTTP agent on 127.0.0.1:9091 so the dashboard's disaster buttons
  can cut links, fail switches and degrade links in the real emulation.
* --scale shrinks every rate (links and flows) for slower machines; pass the
  same value to the controller with DRNA_SCALE.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mininet.cli import CLI  # noqa: E402
from mininet.link import TCLink  # noqa: E402
from mininet.log import info, setLogLevel  # noqa: E402
from mininet.net import Mininet  # noqa: E402
from mininet.node import OVSSwitch, RemoteController  # noqa: E402
from mininet.topo import Topo  # noqa: E402

from core.scenarios import SCENARIOS  # noqa: E402
from core.topology import HOST_PORT, HOSTS, LINKS, PORTS, SWITCHES, link_id  # noqa: E402
from core.traffic import CLASSES, FLOWS  # noqa: E402


class WheelTopo(Topo):
    def build(self, scale=1.0, shape=True):
        for s, v in SWITCHES.items():
            self.addSwitch(s, dpid="%016x" % v["dpid"], protocols="OpenFlow13")
        for h, v in HOSTS.items():
            self.addHost(h, ip=v["ip"] + "/24", mac=v["mac"])
            self.addLink(h, v["switch"], port2=HOST_PORT)
        for a, b, bw, delay, _kind in LINKS:
            opts = {"bw": bw * scale, "delay": "%dms" % delay} if shape else {}
            self.addLink(a, b, port1=PORTS[(a, b)], port2=PORTS[(b, a)], **opts)


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout


def setup_queues(net, scale):
    """OVS linux-htb QoS with three priority queues on every inter-switch port."""
    for a, b, bw, _d, _k in LINKS:
        for s, n in ((a, b), (b, a)):
            intf = net.get(s).connectionsTo(net.get(n))[0][0].name
            rate = int(bw * scale * 1e6)
            sh("ovs-vsctl -- set port %s qos=@q -- --id=@q create qos type=linux-htb "
               "other-config:max-rate=%d queues:1=@q1 queues:2=@q2 queues:3=@q3 "
               "-- --id=@q1 create queue other-config:min-rate=%d other-config:max-rate=%d other-config:priority=0 "
               "-- --id=@q2 create queue other-config:min-rate=%d other-config:max-rate=%d other-config:priority=1 "
               "-- --id=@q3 create queue other-config:min-rate=%d other-config:max-rate=%d other-config:priority=2"
               % (intf, rate, int(rate * .5), rate, int(rate * .3), rate, int(rate * .05), rate))
    info("*** linux-htb queues installed on all switch ports\n")


def start_traffic(net, scale):
    for i, f in enumerate(FLOWS):
        port = 5001 + i
        dst, src = net.get(f.dst), net.get(f.src)
        dst.cmd("iperf -u -s -p %d > /tmp/drna_srv_%s.log 2>&1 &" % (port, f.id))
        tos = CLASSES[f.cls]["dscp"] << 2
        src.cmd("iperf -u -c %s -p %d -b %.2fM -S 0x%x -t 100000 -i 5 > /tmp/drna_cli_%s.log 2>&1 &"
                % (HOSTS[f.dst]["ip"], port, f.mbps * scale, tos, f.id))
    info("*** %d iperf UDP flows started\n" % len(FLOWS))


class Disasters:
    """Applies scenario actions to the running Mininet network."""

    def __init__(self, net, qos):
        self.net, self.qos = net, qos
        self.down_links, self.down_switches, self.degraded = set(), set(), set()
        self.lock = threading.Lock()

    def _link(self, a, b):
        return self.net.linksBetween(self.net.get(a), self.net.get(b))[0]

    def fail_link(self, a, b):
        self.net.configLinkStatus(a, b, "down")
        self.down_links.add(link_id(a, b))

    def repair_link(self, a, b):
        self.net.configLinkStatus(a, b, "up")
        self.down_links.discard(link_id(a, b))

    def fail_switch(self, s):
        for a, b, *_ in LINKS:
            if s in (a, b):
                self.net.configLinkStatus(a, b, "down")
        sh("ovs-vsctl del-controller %s" % s)
        self.down_switches.add(s)

    def repair_switch(self, s):
        sh("ovs-vsctl set-controller %s tcp:127.0.0.1:6653" % s)
        for a, b, *_ in LINKS:
            if s in (a, b) and link_id(a, b) not in self.down_links:
                other = b if a == s else a
                if other not in self.down_switches:
                    self.net.configLinkStatus(a, b, "up")
        self.down_switches.discard(s)

    def degrade_link(self, a, b, loss, mult):
        link = self._link(a, b)
        for intf in (link.intf1, link.intf2):
            self._netem(intf.name, "loss %.1f%%" % (loss * 100))
        self.degraded.add((a, b))

    def _netem(self, dev, spec):
        if self.qos:  # attach netem under each htb leaf class created by OVS
            for line in sh("tc class show dev %s" % dev).splitlines():
                parts = line.split()
                if len(parts) > 2 and parts[0] == "class":
                    cid = parts[2]
                    sh("tc qdisc replace dev %s parent %s handle %d: netem %s"
                       % (dev, cid, 100 + int(cid.split(":")[1], 16), spec))
        else:
            sh("tc qdisc change dev %s parent 5:1 netem %s || true" % (dev, spec))

    def restore(self):
        for s in list(self.down_switches):
            self.repair_switch(s)
        for lid in list(self.down_links):
            a, b = lid.split("-")
            self.repair_link(a, b)
        for a, b in list(self.degraded):
            link = self._link(a, b)
            for intf in (link.intf1, link.intf2):
                self._netem(intf.name, "loss 0%")
        self.degraded.clear()

    def scenario(self, name, lead=0.0):
        """Schedule the damage `lead` seconds from now (the early-warning window)."""
        for delay, op, args in SCENARIOS[name]["actions"]:
            threading.Timer(lead + delay, self.run, (op, args)).start()

    def run(self, op, args):
        with self.lock:
            getattr(self, op)(*args)

    def handle(self, cmd):
        op = cmd.get("op")
        if op == "scenario":
            self.scenario(cmd["name"], float(cmd.get("lead", 0.0)))
        elif op == "restore":
            with self.lock:
                self.restore()
        elif op == "toggle" and cmd.get("kind") == "link":
            a, b = cmd["a"], cmd["b"]
            self.run("repair_link" if link_id(a, b) in self.down_links else "fail_link", (a, b))
        elif op == "toggle" and cmd.get("kind") == "switch":
            s = cmd["id"]
            self.run("repair_switch" if s in self.down_switches else "fail_switch", (s,))
        else:
            return {"ok": False, "error": "unknown command"}
        return {"ok": True}


def serve_agent(disasters, port=9091):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                out = disasters.handle(body)
            except Exception as exc:  # noqa: BLE001
                out = {"ok": False, "error": repr(exc)}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    info("*** Disaster agent listening on http://127.0.0.1:%d/cmd\n" % port)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", type=float, default=1.0, help="multiply every link and flow rate")
    ap.add_argument("--no-qos", action="store_true", help="TCLink shaping instead of OVS priority queues")
    ap.add_argument("--userspace", action="store_true", help="OVS userspace datapath (no kernel module)")
    ap.add_argument("--no-traffic", action="store_true")
    ap.add_argument("--controller", default="127.0.0.1:6653")
    ap.add_argument("--no-cli", action="store_true", help="run headless until Ctrl+C or SIGTERM")
    args = ap.parse_args()
    setLogLevel("info")

    qos = not args.no_qos
    ip, port = args.controller.split(":")
    switch = OVSSwitch
    if args.userspace:
        class UserSwitch(OVSSwitch):
            def __init__(self, name, **kw):
                kw["datapath"] = "user"
                super().__init__(name, **kw)
        switch = UserSwitch
    net = Mininet(topo=WheelTopo(scale=args.scale, shape=not qos), switch=switch, link=TCLink,
                  controller=RemoteController("c0", ip=ip, port=int(port)), autoSetMacs=False)
    net.start()
    net.staticArp()
    if qos:
        setup_queues(net, args.scale)
    disasters = Disasters(net, qos)
    serve_agent(disasters)
    if not args.no_traffic:
        start_traffic(net, args.scale)
    if args.no_cli:
        info("*** Ready. Running without a CLI; stop with Ctrl+C\n")
        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        try:
            stop.wait()
        except KeyboardInterrupt:
            pass
    else:
        info("*** Ready. Use the dashboard, or the Mininet CLI (try: pingall, ctrl ping hospA)\n")
        CLI(net)
    for h in net.hosts:
        h.cmd("pkill -f iperf")
    net.stop()


if __name__ == "__main__":
    main()
