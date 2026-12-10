"""Benchmark: four control-plane designs against four disasters, several seeds each."""
import statistics

from .emulator import Engine
from .scenarios import SCENARIOS

APPROACHES = {
    "legacy":   {"label": "Legacy OSPF", "mode": "legacy", "fast_failover": False, "qos": False, "routing": "dijkstra"},
    "reactive": {"label": "SDN reactive", "mode": "sdn", "fast_failover": False, "qos": False, "routing": "dijkstra"},
    "resilient": {"label": "SDN + failover + QoS", "mode": "sdn", "fast_failover": True, "qos": True, "routing": "dijkstra"},
    "rl":       {"label": "SDN + failover + QoS + RL", "mode": "sdn", "fast_failover": True, "qos": True, "routing": "qlearning"},
}

WARMUP, DURATION, DT = 1.0, 8.0, 0.01


def run_one(scenario, approach, seed=0, load=1.0):
    cfg = APPROACHES[approach]
    eng = Engine(routing=cfg["routing"], mode=cfg["mode"], fast_failover=cfg["fast_failover"],
                 qos=cfg["qos"], load=load, seed=seed, history_len=10000, history_every=0.05)
    while eng.t < WARMUP - 1e-9:
        eng.step(DT)
    eng.trigger(scenario)
    while eng.t < WARMUP + DURATION - 1e-9:
        eng.step(DT)
    a = eng.acc
    rec = [r["ms"] for r in eng.recoveries]
    crit_rec = [r["ms"] for r in eng.recoveries if r["cls"] == "critical"]
    dem = sum(a["dem_" + c] for c in ("critical", "standard", "best"))
    dlv = sum(a["del_" + c] for c in ("critical", "standard", "best"))
    return {
        "recovery_ms": statistics.mean(rec) if rec else 0.0,
        "critical_recovery_ms": statistics.mean(crit_rec) if crit_rec else 0.0,
        "affected": len(rec),
        "critical_delivery": 100 * a["del_critical"] / a["dem_critical"],
        "standard_delivery": 100 * a["del_standard"] / a["dem_standard"],
        "best_delivery": 100 * a["del_best"] / a["dem_best"],
        "loss": 100 * (1 - dlv / dem),
        "critical_latency": a["lat_w"] / a["lat_n"] if a["lat_n"] else 0.0,
        "timeline": [{"t": round(h["t"] - WARMUP, 2), "critical": h["critical"],
                      "critical_demand": h["critical_demand"]} for h in eng.history],
    }


def run_all(seeds=3, progress=None):
    keys = [(s, a) for s in SCENARIOS for a in APPROACHES]
    total, done = len(keys) * seeds, 0
    results = {}
    for s, a in keys:
        runs = []
        for seed in range(seeds):
            runs.append(run_one(s, a, seed))
            done += 1
            if progress:
                progress(done / total)
        agg = {k: statistics.mean(r[k] for r in runs) for k in runs[0] if k != "timeline"}
        agg["timeline"] = runs[0]["timeline"]
        results.setdefault(s, {})[a] = agg
    return summarise(results)


def _fmt_x(x):
    return ("%.0f" % x) if x >= 10 else ("%.1f" % x)


def summarise(results):
    sc = list(SCENARIOS)
    mean = lambda a, k: statistics.mean(results[s][a][k] for s in sc)
    # recovery only means something where flows actually lost their path
    cut_sc = [s for s in sc if results[s]["legacy"]["affected"] > 0] or sc
    rmean = lambda a: statistics.mean(results[s][a]["recovery_ms"] for s in cut_sc)
    legacy_rec, react_rec, res_rec = rmean("legacy"), rmean("reactive"), rmean("resilient")
    speedup = legacy_rec / res_rec if res_rec else 0
    crit_res, crit_react = mean("resilient", "critical_delivery"), mean("reactive", "critical_delivery")
    crit_leg = mean("legacy", "critical_delivery")
    lat_res, lat_react = mean("resilient", "critical_latency"), mean("reactive", "critical_latency")
    loss_react = 100 - crit_react
    loss_res = 100 - crit_res
    cut = 100 * (1 - loss_res / loss_react) if loss_react > 0 else 0
    fl = results["flood"]
    rl_gain = (fl["resilient"]["critical_delivery"], fl["rl"]["critical_delivery"])

    headline = ("Fast-failover SDN restored traffic %sx faster than OSPF-style convergence "
                "and delivered %.1f%% of emergency traffic during disasters"
                % (_fmt_x(speedup), crit_res))
    kpis = [
        {"value": "%.1f" % res_rec, "unit": "ms", "label": "Mean recovery",
         "note": "Fast-failover groups switch locally, with no controller round trip"},
        {"value": _fmt_x(speedup), "unit": "x", "label": "Faster than OSPF",
         "note": "Legacy routing waits %.1f s on average for dead timers" % (legacy_rec / 1000)},
        {"value": "%.1f" % (react_rec / res_rec if res_rec else 0), "unit": "x", "label": "Faster than reactive SDN",
         "note": "Reactive SDN needs PortStatus, compute and FlowMod: %.1f ms" % react_rec},
        {"value": "%.1f" % crit_res, "unit": "%", "label": "Emergency delivered",
         "note": "Versus %.1f%% for reactive SDN and %.1f%% for OSPF" % (crit_react, crit_leg)},
        {"value": "%.0f" % cut, "unit": "%", "label": "Emergency loss avoided",
         "note": "Priority queues give emergency flows the bandwidth first"},
        {"value": "%.1f" % (rl_gain[1] - rl_gain[0]), "unit": "pts", "label": "Q-learning gain in flood",
         "note": "Emergency delivery %.1f%% to %.1f%% by avoiding lossy links" % rl_gain},
    ]

    labels = [SCENARIOS[s]["label"].split(",")[0] for s in sc]
    approaches = [{"key": a, "label": APPROACHES[a]["label"]} for a in APPROACHES]

    def series(metric):
        return {a: [round(results[s][a][metric], 3) for s in sc] for a in APPROACHES}

    worst = min(sc, key=lambda s: results[s]["reactive"]["critical_delivery"])
    charts = {
        "recovery": {
            "title": "Fast-failover recovers in milliseconds; OSPF-style routing takes seconds",
            "labels": labels, "series": series("recovery_ms"), "unit": "ms", "log": True},
        "delivery": {
            "title": "With priority queues, emergency delivery stays above %.0f%% in every disaster; "
                     "without them it falls to %.0f%% in the %s"
                     % (min(results[s]["resilient"]["critical_delivery"] for s in sc) // 1,
                        results[worst]["reactive"]["critical_delivery"],
                        SCENARIOS[worst]["label"].split(",")[0].lower()),
            "labels": labels, "series": series("critical_delivery"), "unit": "%"},
        "timeline": {
            "title": "In the earthquake, emergency throughput barely dips with fast-failover",
            "series": {a: results["earthquake"][a]["timeline"] for a in ("legacy", "reactive", "resilient")}},
        "latency": {
            "title": "Emergency latency falls from %.1f ms to %.1f ms with priority queues" % (lat_react, lat_res),
            "labels": labels, "series": series("critical_latency"), "unit": "ms"},
    }
    plain = {"legacy": "Traditional routing, no SDN",
             "reactive": "SDN controller recomputes paths",
             "resilient": "Our design: backup paths in switches + priority queues",
             "rl": "Our design + Q-learning routing"}
    designs = [{"key": a, "label": APPROACHES[a]["label"], "plain": plain[a],
                "recovery_ms": round(rmean(a), 2),
                "critical_delivery": round(mean(a, "critical_delivery"), 2),
                "critical_latency": round(mean(a, "critical_latency"), 2)} for a in APPROACHES]
    kpis = [kpis[0], kpis[1], kpis[3], kpis[4]]
    return {"headline": headline, "kpis": kpis, "charts": charts, "approaches": approaches, "designs": designs,
            "scenarios": [{"key": s, "label": SCENARIOS[s]["label"]} for s in sc],
            "table": {s: {a: {k: round(v, 3) for k, v in results[s][a].items() if k != "timeline"}
                          for a in APPROACHES} for s in sc}}
