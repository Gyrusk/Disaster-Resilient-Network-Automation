"""Core checks:  python -m unittest discover tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.emulator import Engine  # noqa: E402
from core.netstate import NetState  # noqa: E402
from core.qrouter import QRouter  # noqa: E402
from core.routing import compile_tables, detours, shortest  # noqa: E402
from core.topology import LINKS, PORTS, SWITCHES  # noqa: E402
from core.traffic import FLOWS  # noqa: E402


class TopologyTests(unittest.TestCase):
    def test_ports_unique_per_switch(self):
        for s in SWITCHES:
            ports = [p for (sw, _), p in PORTS.items() if sw == s]
            self.assertEqual(len(ports), len(set(ports)))
            self.assertNotIn(1, ports)        # port 1 is reserved for the host

    def test_wheel_shape(self):
        self.assertEqual(len(LINKS), 16)


class RoutingTests(unittest.TestCase):
    def test_detours_avoid_protected_hop(self):
        G = NetState().graph()
        p = shortest(G, "s1", "s3")
        for i, d in detours(G, p).items():
            self.assertEqual(d[-1], "s3")
            hops = {frozenset(h) for h in zip(d, d[1:])}
            self.assertNotIn(frozenset((p[i], p[i + 1])), hops)

    def test_tables_have_groups_when_failover_on(self):
        G = NetState().graph()
        asg = [(f, shortest(G, "s1", "s3"), detours(G, shortest(G, "s1", "s3"))) for f in FLOWS[:1]]
        self.assertTrue(compile_tables(asg, fast_failover=True)["s1"]["groups"])
        self.assertFalse(compile_tables(asg, fast_failover=False)["s1"]["groups"])

    def test_qrouter_matches_dijkstra_on_clean_network(self):
        ns = NetState()
        G = ns.graph()
        qr = QRouter(seed=3)
        qr.train(G, lambda a, b: ns.eff_delay(a, b), ["s3"], episodes=600)
        self.assertEqual(qr.path(G, "s7", "s3"), shortest(G, "s7", "s3"))


class EmulatorTests(unittest.TestCase):
    def run_quake(self, **cfg):
        e = Engine(**cfg)
        for _ in range(10):
            e.step(0.05)
        e.trigger("earthquake")
        for _ in range(100):
            e.step(0.05)
        return e

    def test_all_flows_survive_earthquake(self):
        e = self.run_quake()
        self.assertTrue(all(f.status == "ok" for f in e.flows))

    def test_failover_faster_than_legacy(self):
        ff = self.run_quake(fast_failover=True)
        legacy = self.run_quake(mode="legacy")
        mean = lambda e: sum(r["ms"] for r in e.recoveries) / len(e.recoveries)
        self.assertLess(mean(ff) * 50, mean(legacy))

    def test_qos_protects_emergency_traffic(self):
        on = self.run_quake(qos=True).snapshot()["kpis"]["critical_delivery"]
        off = self.run_quake(qos=False).snapshot()["kpis"]["critical_delivery"]
        self.assertGreaterEqual(on, 99.0)
        self.assertGreater(on, off)


if __name__ == "__main__":
    unittest.main()
