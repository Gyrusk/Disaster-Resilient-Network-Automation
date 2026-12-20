"""Dashboard backend.

Two sources of network state:
  emulator (default) - runs core.emulator.Engine in real time, works on any OS.
  live               - set DRNA_SOURCE=live. The Ryu/os-ken controller running
                       against Mininet POSTs its state to /api/live/ingest, and
                       disaster buttons are forwarded to the Mininet agent.

Run:  python -m uvicorn dashboard.server:app --port 8000
"""
import asyncio
import json
import os
import sys
import threading
import time
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.emulator import Engine  # noqa: E402
from core.experiments import APPROACHES, run_all  # noqa: E402
from core.scenarios import SCENARIOS  # noqa: E402
from core.topology import LINKS, SWITCHES, ZONES  # noqa: E402

SOURCE = os.environ.get("DRNA_SOURCE", "emulator")
AGENT = os.environ.get("DRNA_AGENT", "http://127.0.0.1:9091")
TICK, PUSH = 0.1, 0.25
STATIC = Path(__file__).resolve().parent / "static"

engine = Engine()
clients = set()
live = {"snapshot": None, "tables": {}, "config": dict(engine.cfg), "seen": 0.0}
bench = {"running": False, "progress": 0.0, "result": None, "error": None, "started": None, "seconds": None}
lock = threading.Lock()

# Show the saved benchmark straight away, so the Results tab is never empty.
_saved = ROOT / "docs" / "benchmark_results.json"
if _saved.exists():
    try:
        bench["result"] = json.loads(_saved.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass


def _live_scenario():
    """Disaster state for live mode: the dashboard owns the timeline, Mininet does the damage."""
    w = live.get("warning")
    if not w:
        return {"scenario": None, "scenario_label": None, "zone": None, "epicenter": None, "warning": None}
    sc = SCENARIOS[w["scenario"]]
    left = w["impact_at"] - time.time()
    return {"scenario": w["scenario"], "scenario_label": sc["label"], "zone": sc["zone"],
            "epicenter": sc.get("epicenter"),
            "warning": {"label": sc["warning"]["label"], "zone": sc["zone"], "impact_in": round(max(0.0, left), 2),
                        "acted": bool(live["config"].get("early_warning")), "moved": live.get("moved", 0)}
            if sc.get("warning") else None}


def snapshot():
    if SOURCE == "live":
        snap = live["snapshot"]
        if snap is None or time.time() - live["seen"] > 5:
            snap = engine.snapshot()
            snap.update(source="live-waiting", flows=[], events=[], history=[])
        snap = dict(snap, zones=ZONES, **_live_scenario())
        return snap
    with lock:
        return engine.snapshot()


async def broadcast(data):
    msg = json.dumps(data)
    for ws in list(clients):
        try:
            await ws.send_text(msg)
        except Exception:
            clients.discard(ws)


async def loop():
    last, last_push = time.monotonic(), 0.0
    while True:
        await asyncio.sleep(TICK)
        now = time.monotonic()
        if SOURCE == "emulator":
            with lock:
                engine.step(min(now - last, 0.5))
        last = now
        if now - last_push >= PUSH and clients:
            last_push = now
            await broadcast(snapshot())


@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(loop())
    yield
    task.cancel()


app = FastAPI(title="Disaster Resilient Network Automation", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


def _agent(cmd):
    req = urllib.request.Request(AGENT + "/cmd", data=json.dumps(cmd).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return json.loads(r.read() or b"{}")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, "Mininet agent unreachable at %s: %s" % (AGENT, exc))


@app.get("/api/meta")
def meta():
    return {"source": SOURCE,
            "scenarios": [{"key": k, "label": v["label"], "summary": v["summary"], "zone": v["zone"],
                           "warning": v.get("warning")} for k, v in SCENARIOS.items()],
            "approaches": [{"key": k, "label": v["label"]} for k, v in APPROACHES.items()],
            "zoneLabel": {k: v["label"] for k, v in ZONES.items()},
            "zoneSwitches": {k: sorted(set(v["switches"]) | {s for l in v["links"] for s in l}) for k, v in ZONES.items()},
            "sw": {k: {"x": v["x"], "y": v["y"], "label": v["label"]} for k, v in SWITCHES.items()},
            "links": [[a, b] for a, b, *_ in LINKS]}


@app.get("/api/state")
def state():
    return snapshot()


@app.post("/api/config")
def config(body: dict):
    allowed = {k: body[k] for k in ("routing", "mode", "fast_failover", "qos", "load",
                                    "risk_aware", "early_warning") if k in body}
    if "load" in allowed:
        allowed["load"] = max(0.3, min(2.0, float(allowed["load"])))
    if SOURCE == "live":
        live["config"].update(allowed)
        return {"ok": True, "config": live["config"]}
    with lock:
        engine.configure(**allowed)
        return {"ok": True, "config": engine.cfg}


@app.post("/api/disaster")
def disaster(body: dict):
    name = body.get("scenario")
    if name not in SCENARIOS:
        raise HTTPException(400, "unknown scenario")
    if SOURCE == "live":
        warn = SCENARIOS[name].get("warning")
        lead = warn["lead"] if warn else 0.0
        live["warning"] = {"scenario": name, "zone": SCENARIOS[name]["zone"], "impact_at": time.time() + lead,
                           "id": time.time()}
        return _agent({"op": "scenario", "name": name, "lead": lead})
    with lock:
        engine.trigger(name)
    return {"ok": True}


@app.post("/api/restore")
def restore():
    if SOURCE == "live":
        live["warning"] = None
        return _agent({"op": "restore"})
    with lock:
        engine.restore()
    return {"ok": True}


@app.post("/api/toggle")
def toggle(body: dict):
    kind = body.get("kind")
    if SOURCE == "live":
        return _agent({"op": "toggle", **body})
    with lock:
        if kind == "link":
            engine.toggle_link(body["a"], body["b"])
        elif kind == "switch":
            engine.toggle_switch(body["id"])
        else:
            raise HTTPException(400, "kind must be link or switch")
    return {"ok": True}


@app.get("/api/flowtables")
def flowtables():
    if SOURCE == "live":
        return live["tables"]
    with lock:
        return engine.flow_tables()


def _bench_worker(seeds):
    try:
        bench["result"] = run_all(seeds=seeds, progress=lambda p: bench.__setitem__("progress", p))
    except Exception as exc:  # noqa: BLE001
        bench["error"] = repr(exc)
    finally:
        bench["running"] = False
        bench["seconds"] = round(time.time() - bench["started"], 1)


@app.post("/api/benchmark")
def start_benchmark(body: dict | None = None):
    if bench["running"]:
        return {"ok": False, "running": True}
    seeds = int((body or {}).get("seeds", 3))
    bench.update(running=True, progress=0.0, error=None, started=time.time(), seconds=None)
    threading.Thread(target=_bench_worker, args=(max(1, min(seeds, 10)),), daemon=True).start()
    return {"ok": True}


@app.get("/api/benchmark")
def benchmark_status():
    return bench


@app.post("/api/live/ingest")
def ingest(body: dict):
    """Called by the controller every second; the reply carries the dashboard's config."""
    live["tables"] = body.pop("tables", live["tables"])
    live["moved"] = body.pop("moved_early", live.get("moved", 0))
    live["snapshot"] = body
    live["seen"] = time.time()
    w = live.get("warning")
    return {"config": live["config"],
            "warning": {"id": w["id"], "zone": w["zone"], "scenario": w["scenario"]} if w else None}


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    clients.add(sock)
    try:
        await sock.send_text(json.dumps(snapshot()))
        while True:
            await sock.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(sock)
