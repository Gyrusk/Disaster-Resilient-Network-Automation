"""Resilient SDN controller for Ryu or os-ken (OpenFlow 1.3).

What it does
  * Proactively installs a path for every flow in core.traffic.FLOWS, computed
    by shortest path or by the Q-learning router (core.qrouter).
  * Installs OpenFlow fast-failover groups so each switch already holds a
    backup port for every protected hop: the data plane survives a cut before
    the controller even hears about it.
  * Tags each class with set_queue so OVS linux-htb queues give emergency
    traffic priority (queues are created by mininet/disaster_topo.py).
  * Listens for PortStatus and switch disconnects, recomputes and pushes only
    the rules that changed (diff-based, make-before-break).
  * Polls port and flow statistics every second: link utilisation and real
    packet loss (tx on one end versus rx on the other) feed the Q-learning cost.
  * Posts its state to the dashboard (DRNA_DASHBOARD, default
    http://127.0.0.1:8000) and picks up routing / QoS / failover settings
    from the reply.

Run (inside WSL / Linux):
    osken-manager controller/resilient_controller.py      # os-ken
    ryu-manager   controller/resilient_controller.py      # classic Ryu
"""
import json
import os
import sys
import time
import urllib.request
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:  # classic Ryu
    from ryu.base import app_manager
    from ryu.controller import ofp_event
    from ryu.controller.handler import CONFIG_DISPATCHER, DEAD_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
    from ryu.lib import hub
    from ryu.ofproto import ofproto_v1_3
    BaseApp = app_manager.RyuApp
except ImportError:  # maintained fork
    from os_ken.base import app_manager
    from os_ken.controller import ofp_event
    from os_ken.controller.handler import CONFIG_DISPATCHER, DEAD_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
    from os_ken.lib import hub
    from os_ken.ofproto import ofproto_v1_3
    BaseApp = app_manager.OSKenApp

from core.netstate import NetState  # noqa: E402
from core.qrouter import QRouter  # noqa: E402
from core.routing import compile_tables, detours, endpoints, host_path, shortest  # noqa: E402
from core.topology import (DPID_TO_SWITCH, HOST_PORT, HOSTS, PORTS, SWITCH_ZONES, SWITCHES,  # noqa: E402
                           link_zones, neighbour_on_port, port_to)
from core.traffic import FLOWS  # noqa: E402

DASHBOARD = os.environ.get("DRNA_DASHBOARD", "http://127.0.0.1:8000")
SCALE = float(os.environ.get("DRNA_SCALE", "1.0"))     # must match mininet --scale
COOKIE_BASE = 0xD7A0000
LOSS_PENALTY_MS = 400.0
RISK_PENALTY_MS = 200.0
WIRE_TO_PAYLOAD = 1470.0 / 1512.0


class ResilientController(BaseApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cfg = {"routing": "dijkstra", "mode": "sdn", "fast_failover": True, "qos": True, "load": 1.0,
                    "risk_aware": True, "early_warning": True}
        self.risk, self.warn_id, self.moved_early = None, None, 0
        self.dps = {}
        self.ns = NetState()
        for s in self.ns.switch_up:
            self.ns.switch_up[s] = False             # up once it connects
        self.qr = QRouter(seed=1)
        self.paths = {f.id: None for f in FLOWS}
        self.dets = {f.id: {} for f in FLOWS}
        self.installed = {s: {"flows": {}, "groups": {}} for s in SWITCHES}
        self.evlog = deque(maxlen=150)
        self.history = deque(maxlen=240)
        self.t0 = time.time()
        self.port_prev, self.port_rate = {}, {}       # (sw, port) -> (tx_bytes, rx_bytes, t) / (tx_bps, rx_bps)
        self.flow_prev, self.flow_rate = {}, {}       # flow id -> bytes / Mbps delivered
        self.loss = {}                                # directed (a, b) -> measured loss
        self.port_up = {}                             # (sw, port) -> last reported state
        self.pkts = {}                                # (sw, prio, in_port, src, dst) -> packet count
        self.recoveries = []
        hub.spawn(self._stats_loop)
        hub.spawn(self._report_loop)
        self.log("info", "Controller started, waiting for %d switches" % len(SWITCHES))

    # ------------------------------------------------------------ helpers
    def now(self):
        return round(time.time() - self.t0, 2)

    def log(self, kind, text):
        self.evlog.appendleft({"t": self.now(), "kind": kind, "text": text})
        self.logger.info("[%s] %s", kind, text)

    def link_cost(self, a, b):
        L = self.ns.link(a, b)
        util = self._util(a, b)
        q = 0.8 * min(util, 0.95) / (1 - min(util, 0.95))
        return (L["delay"] + q + self.loss.get((a, b), 0.0) * LOSS_PENALTY_MS
                + (RISK_PENALTY_MS if self._risky(a, b) else 0.0))

    def _risky(self, a, b):
        z = self.risk
        return bool(z) and (z in link_zones(a, b) or z in SWITCH_ZONES[a] or z in SWITCH_ZONES[b])

    def _graph(self):
        """Routing graph; under an early warning, links in the threatened zone cost extra."""
        G = self.ns.graph()
        if self.risk:
            for a, b, d in G.edges(data=True):
                if self._risky(a, b):
                    d["delay"] += RISK_PENALTY_MS
        return G

    def _util(self, a, b):
        bps = self.port_rate.get((a, port_to(a, b)), (0, 0))[0]
        return bps / (self.ns.link(a, b)["bw"] * SCALE * 1e6)

    def _compute(self, spec, G):
        s, d = endpoints(spec)
        if self.cfg["routing"] == "qlearning":
            p = self.qr.path(G, s, d)
            if p:
                return p
        return shortest(G, s, d)

    # ------------------------------------------------------------ switch lifecycle
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def features(self, ev):
        dp = ev.msg.datapath
        sw = DPID_TO_SWITCH.get(dp.id)
        if not sw:
            return
        self.dps[sw] = dp
        self.installed[sw] = {"flows": {}, "groups": {}}
        ofp, p = dp.ofproto, dp.ofproto_parser
        dp.send_msg(p.OFPFlowMod(dp, command=ofp.OFPFC_DELETE, table_id=ofp.OFPTT_ALL,
                                 out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY))
        dp.send_msg(p.OFPGroupMod(dp, command=ofp.OFPGC_DELETE, group_id=ofp.OFPG_ALL))
        self.ns.set_switch(sw, True)
        self.log("ok", "Switch %s (%s) connected" % (sw, SWITCHES[sw]["label"]))
        self.reroute("switch %s up" % sw)

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def state_change(self, ev):
        dp = ev.datapath
        sw = DPID_TO_SWITCH.get(dp.id)
        if ev.state == DEAD_DISPATCHER and sw and self.dps.get(sw) is dp:
            del self.dps[sw]
            self.ns.set_switch(sw, False)
            self.log("fail", "Switch %s (%s) lost" % (sw, SWITCHES[sw]["label"]))
            self.reroute("switch %s down" % sw)

    @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
    def port_status(self, ev):
        t_rx = time.perf_counter()
        msg = ev.msg
        sw = DPID_TO_SWITCH.get(msg.datapath.id)
        ofp = msg.datapath.ofproto
        nbr = neighbour_on_port(sw, msg.desc.port_no) if sw else None
        if not nbr:
            return
        down = bool(msg.desc.state & ofp.OFPPS_LINK_DOWN) or bool(msg.desc.config & ofp.OFPPC_PORT_DOWN) \
            or msg.reason == ofp.OFPPR_DELETE
        # a link is up only when the ports at both ends say so; the two ends report
        # separately and in any order, so one stale "up" must not revive a dead link
        self.port_up[(sw, msg.desc.port_no)] = not down
        up = self.port_up.get((sw, port_to(sw, nbr)), True) and self.port_up.get((nbr, port_to(nbr, sw)), True)
        if self.ns.link(sw, nbr)["up"] == up:
            return
        self.ns.set_link(sw, nbr, up)
        down = not up
        self.log("fail" if down else "ok", "Link %s-%s %s (PortStatus from %s)" % (sw, nbr, "down" if down else "up", sw))
        self.reroute("link %s-%s" % (sw, nbr), t_rx)

    # ------------------------------------------------------------ routing
    def reroute(self, cause, t_rx=None):
        t0 = t_rx or time.perf_counter()
        G = self._graph()
        if self.cfg["routing"] == "qlearning":
            dests = sorted({endpoints(f)[1] for f in FLOWS})
            self.qr.train(G, self.link_cost, dests, episodes=60 if self.qr.total_episodes else 300)
        changed = []
        for f in FLOWS:
            old = self.paths[f.id]
            new = self._compute(f, G)
            broken = old is not None and not self.ns.path_usable(old)
            if new == old and not broken:
                continue
            if old and not broken and new and self.cfg["routing"] == "qlearning":
                # hysteresis: only move a healthy flow for a clear gain
                if sum(self.link_cost(a, b) for a, b in zip(new, new[1:])) > 0.85 * sum(
                        self.link_cost(a, b) for a, b in zip(old, old[1:])):
                    continue
            self.paths[f.id] = new
            self.dets[f.id] = detours(G, new, risk_aware=self.cfg["risk_aware"]) if new else {}
            changed.append((f, broken))
        self.install()
        if cause == "early warning":
            self.moved_early = sum(1 for f, broken in changed if not broken)
            self.log("ok", "Moved %d flows out of the danger zone before impact" % self.moved_early)
        ms = (time.perf_counter() - t0) * 1000
        for f, broken in changed:
            if self.paths[f.id] is None:
                self.log("warn", "%s: no path left" % f.name)
            elif broken:
                self.recoveries.append({"t": self.now(), "flow": f.id, "ms": ms})
                self.log("ok", "%s: controller reroute in %.1f ms (%s)" % (f.name, ms, cause))

    def install(self):
        tables = compile_tables([(f, self.paths[f.id], self.dets[f.id]) for f in FLOWS],
                                self.cfg["fast_failover"], self.cfg["qos"])
        idx = {f.id: i for i, f in enumerate(FLOWS, start=1)}
        for sw, dp in list(self.dps.items()):
            want = tables.get(sw, {"flows": [], "groups": []})
            have = self.installed[sw]
            ofp, p = dp.ofproto, dp.ofproto_parser
            want_groups = {g["group_id"]: g for g in want["groups"]}
            want_flows = {(e["priority"], e["match"]["in_port"], e["match"]["ipv4_src"], e["match"]["ipv4_dst"]): e
                          for e in want["flows"]}
            # 1. groups first so new flows can point at them
            for gid, g in want_groups.items():
                if have["groups"].get(gid) == g["buckets"]:
                    continue
                buckets = [p.OFPBucket(watch_port=b["watch_port"], watch_group=ofp.OFPG_ANY,
                                       actions=self._actions(p, b["actions"])) for b in g["buckets"]]
                cmd = ofp.OFPGC_MODIFY if gid in have["groups"] else ofp.OFPGC_ADD
                dp.send_msg(p.OFPGroupMod(dp, cmd, ofp.OFPGT_FF, gid, buckets))
                have["groups"][gid] = g["buckets"]
            # 2. add or modify flows
            for key, e in want_flows.items():
                if have["flows"].get(key) == e["actions"]:
                    continue
                m = e["match"]
                match = p.OFPMatch(in_port=m["in_port"], eth_type=0x0800, ipv4_src=m["ipv4_src"], ipv4_dst=m["ipv4_dst"])
                inst = [p.OFPInstructionActions(ofp.OFPIT_APPLY_ACTIONS, self._actions(p, e["actions"]))]
                dp.send_msg(p.OFPFlowMod(dp, cookie=COOKIE_BASE + idx[e["flow"]], priority=e["priority"],
                                         match=match, instructions=inst,
                                         command=ofp.OFPFC_MODIFY_STRICT if key in have["flows"] else ofp.OFPFC_ADD))
                have["flows"][key] = e["actions"]
            # 3. remove what is no longer wanted
            for key in [k for k in have["flows"] if k not in want_flows]:
                prio, in_port, src, dst = key
                match = p.OFPMatch(in_port=in_port, eth_type=0x0800, ipv4_src=src, ipv4_dst=dst)
                dp.send_msg(p.OFPFlowMod(dp, command=ofp.OFPFC_DELETE_STRICT, priority=prio, match=match,
                                         out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY))
                del have["flows"][key]
            for gid in [g for g in have["groups"] if g not in want_groups]:
                dp.send_msg(p.OFPGroupMod(dp, ofp.OFPGC_DELETE, ofp.OFPGT_FF, gid, []))
                del have["groups"][gid]
            dp.send_msg(p.OFPBarrierRequest(dp))
        self.tables = tables

    @staticmethod
    def _actions(p, actions):
        out = []
        for a in actions:
            kind, val = a.split(":")
            if kind == "output":
                out.append(p.OFPActionOutput(int(val)))
            elif kind == "group":
                out.append(p.OFPActionGroup(int(val)))
            elif kind == "set_queue":
                out.append(p.OFPActionSetQueue(int(val)))
        return out

    # ------------------------------------------------------------ statistics
    def _stats_loop(self):
        while True:
            for dp in list(self.dps.values()):
                p = dp.ofproto_parser
                dp.send_msg(p.OFPPortStatsRequest(dp, 0, dp.ofproto.OFPP_ANY))
                dp.send_msg(p.OFPFlowStatsRequest(dp, table_id=dp.ofproto.OFPTT_ALL))
            hub.sleep(1.0)
            self._estimate_loss()
            if self.cfg["routing"] == "qlearning" and self.dps:
                self.reroute("periodic learning")

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats(self, ev):
        sw = DPID_TO_SWITCH.get(ev.msg.datapath.id)
        t = time.time()
        for st in ev.msg.body:
            key = (sw, st.port_no)
            prev = self.port_prev.get(key)
            self.port_prev[key] = (st.tx_bytes, st.rx_bytes, t)
            if prev and t > prev[2]:
                dt = t - prev[2]
                self.port_rate[key] = ((st.tx_bytes - prev[0]) * 8 / dt, (st.rx_bytes - prev[1]) * 8 / dt)

    def _estimate_loss(self):
        for L in self.ns.links.values():
            for a, b in ((L["a"], L["b"]), (L["b"], L["a"])):
                tx = self.port_rate.get((a, port_to(a, b)), (0, 0))[0]
                rx = self.port_rate.get((b, port_to(b, a)), (0, 0))[1]
                if tx > 1e5:
                    loss = max(0.0, min(1.0, 1 - rx / tx))
                    self.loss[(a, b)] = 0.6 * self.loss.get((a, b), 0.0) + 0.4 * loss

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats(self, ev):
        sw = DPID_TO_SWITCH.get(ev.msg.datapath.id)
        for st in ev.msg.body:
            t = st.duration_sec + st.duration_nsec * 1e-9     # the switch's own clock for this entry
            i = st.cookie - COOKIE_BASE
            if not 1 <= i <= len(FLOWS):
                continue
            m = st.match
            self.pkts[(sw, st.priority, m.get("in_port"), m.get("ipv4_src"), m.get("ipv4_dst"))] = st.packet_count
            f = FLOWS[i - 1]
            if endpoints(f)[1] != sw:
                continue                      # count delivery at the egress switch only
            key = (f.id, st.match.get("in_port"))
            prev = self.flow_prev.get(key)
            self.flow_prev[key] = (st.byte_count, t)
            if prev and t > prev[1] + 0.2:
                # bytes on the wire include 42 B of Ethernet/IP/UDP headers per 1470 B iperf datagram
                rate = (st.byte_count - prev[0]) * 8 / (t - prev[1]) / 1e6 / SCALE * WIRE_TO_PAYLOAD
                self.flow_rate[key] = (rate, time.time())

    # ------------------------------------------------------------ dashboard
    def _flow_delivered(self, fid):
        now = time.time()
        return sum(r for (f, _), (r, seen) in self.flow_rate.items() if f == fid and now - seen < 2.5)

    def snapshot(self):
        flows, ct = [], {}
        for f in FLOWS:
            path = self.paths[f.id]
            # iperf overshoots its -b target by a few %, so cap at demand to keep delivery <= 100 %
            rate = min(self._flow_delivered(f.id), f.mbps * self.cfg["load"])
            lat = sum(self.ns.eff_delay(a, b) for a, b in zip(path, path[1:])) + 0.1 if path else 0
            flows.append({"id": f.id, "name": f.name, "src": f.src, "dst": f.dst, "cls": f.cls,
                          "demand": f.mbps * self.cfg["load"], "rate": round(rate, 2), "latency": round(lat, 2),
                          "status": "ok" if path else "down", "method": "controller",
                          "path": host_path(f, path) if path else []})
            c = ct.setdefault(f.cls, [0.0, 0.0])
            c[0] += rate
            c[1] += f.mbps
        self.history.append({"t": self.now(), "critical": ct["critical"][0], "standard": ct["standard"][0],
                             "best": ct["best"][0], "critical_demand": ct["critical"][1], "critical_latency": 0})
        nodes = [{"id": s, "kind": "switch", "label": v["label"], "x": v["x"], "y": v["y"], "up": self.ns.switch_up[s]}
                 for s, v in SWITCHES.items()]
        nodes += [{"id": h, "kind": "host", "label": v["label"], "x": v["x"], "y": v["y"], "switch": v["switch"], "icon": v["kind"],
                   "ip": v["ip"], "up": self.ns.switch_up[v["switch"]]} for h, v in HOSTS.items()]
        links = [{"id": L["id"], "a": L["a"], "b": L["b"], "bw": L["bw"], "kind": L["kind"],
                  "up": self.ns.link_usable(L["a"], L["b"]), "cut": not L["up"],
                  "loss": round(max(self.loss.get((L["a"], L["b"]), 0), self.loss.get((L["b"], L["a"]), 0)), 3),
                  "degraded": max(self.loss.get((L["a"], L["b"]), 0), self.loss.get((L["b"], L["a"]), 0)) > 0.02,
                  "util": round(max(self._util(L["a"], L["b"]), self._util(L["b"], L["a"])), 3)}
                 for L in self.ns.links.values()]
        crit = [x for x in flows if x["cls"] == "critical" and x["rate"] > 0]
        rec = self.recoveries[-20:]
        tables = {}
        for s in SWITCHES:
            t = getattr(self, "tables", {}).get(s, {"flows": [], "groups": []})
            tables[s] = {"flows": [dict(e, name=next(f.name for f in FLOWS if f.id == e["flow"]),
                                        cls=next(f.cls for f in FLOWS if f.id == e["flow"]),
                                        packets=self.pkts.get((s, e["priority"], e["match"]["in_port"],
                                                               e["match"]["ipv4_src"], e["match"]["ipv4_dst"]), 0))
                                   for e in t["flows"]],
                         "groups": t["groups"], "up": self.ns.switch_up[s], "label": SWITCHES[s]["label"],
                         "dpid": "of:%016x" % SWITCHES[s]["dpid"],
                         "ports": [{"port": HOST_PORT, "peer": h, "up": self.ns.switch_up[s],
                                    "tx": round(self.port_rate.get((s, HOST_PORT), (0, 0))[0] / 1e6 / SCALE, 1)}
                                   for h, v in HOSTS.items() if v["switch"] == s] +
                                  [{"port": p, "peer": b, "up": self.ns.link_usable(a, b),
                                    "tx": round(self.port_rate.get((a, p), (0, 0))[0] / 1e6 / SCALE, 1)}
                                   for (a, b), p in sorted(PORTS.items(), key=lambda kv: kv[1]) if a == s]}
        return {
            "source": "live", "t": self.now(), "config": self.cfg, "scenario": None, "scenario_label": None,
            "nodes": nodes, "links": links, "flows": flows,
            "kpis": {
                "critical_delivery": round(100 * ct["critical"][0] / max(ct["critical"][1], 1e-9), 2),
                "critical_latency": round(sum(x["latency"] for x in crit) / len(crit), 2) if crit else None,
                "last_recovery_ms": round(rec[-1]["ms"], 2) if rec else None,
                "mean_recovery_ms": round(sum(r["ms"] for r in rec) / len(rec), 2) if rec else None,
                "recovered": len(rec), "links_down": self.ns.links_down(), "links_total": len(self.ns.links),
                "switches_down": self.ns.switches_down(),
                "flows_ok": sum(1 for x in flows if x["status"] == "ok"), "flows_total": len(flows),
                "throughput": round(sum(v[0] for v in ct.values()), 1),
            },
            "learning": {"episodes": self.qr.total_episodes, "last_train_ms": round(self.qr.last_train_ms, 1)}
            if self.cfg["routing"] == "qlearning" else None,
            "events": list(self.evlog)[:40], "history": list(self.history), "tables": tables,
            "moved_early": self.moved_early,
        }

    def _report_loop(self):
        while True:
            hub.sleep(1.0)
            try:
                body = json.dumps(self.snapshot()).encode()
                req = urllib.request.Request(DASHBOARD + "/api/live/ingest", data=body,
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=2) as r:
                    reply = json.loads(r.read())
                    cfg = reply.get("config", {})
                    self._on_warning(reply.get("warning"))
            except Exception as exc:  # noqa: BLE001
                self.logger.debug("dashboard unreachable: %s", exc)
                continue
            changed = {k: cfg[k] for k in ("routing", "fast_failover", "qos", "load", "risk_aware", "early_warning")
                       if k in cfg and cfg[k] != self.cfg[k]}
            if changed:
                self.cfg.update(changed)
                self.log("info", "Dashboard changed " + ", ".join("%s=%s" % kv for kv in changed.items()))
                self.reroute("config change")

    def _on_warning(self, w):
        """Early warning relayed by the dashboard: steer traffic out of the zone before impact."""
        wid = w["id"] if w else None
        if wid == self.warn_id:
            return
        self.warn_id = wid
        if w and self.cfg["early_warning"] and w.get("zone"):
            self.risk = w["zone"]
            self.log("warn", "Early warning for %s: zone %s at risk" % (w["scenario"], w["zone"]))
            self.reroute("early warning")
        elif not w and self.risk:
            self.risk, self.moved_early = None, 0
            self.reroute("warning cleared")
