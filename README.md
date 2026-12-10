# Disaster Resilient Network Automation

A self-healing Software Defined Network for disaster response. When an earthquake, flood or power cut takes out links and switches, the network reroutes itself in milliseconds and keeps hospitals, fire crews and relief camps connected first.

![Dashboard during an earthquake](docs/images/earthquake.png)

**Demo video (1080p, 65 s):** [watch brag-output/brag.mp4](brag-output/brag.mp4)

## Highlights

- **6.2 ms mean recovery** using OpenFlow 1.3 fast-failover groups. OSPF-style routing takes 2.8 s, so this is **452 times faster**.
- **99.3% of emergency traffic delivered** during disasters, thanks to DSCP priority queues. Without SDN it is 78%.
- **Q-learning routing** learns from measured delay, load and loss, and avoids links that are damaged but still up.
- **Live dashboard** with the topology, one-click disaster scenarios, OpenFlow flow tables and a benchmark.

## How it works

![Architecture](docs/architecture.svg)

1. **Proactive paths.** The controller installs a path for each of 9 service flows across a 9-switch "wheel" network: a fast core switch plus a ring of edge switches.
2. **Backup ports already in the switches.** For every hop, a detour that avoids that link and the next switch is compiled into a *fast-failover group*. When a port goes down, the switch moves to the backup on its own, with no round trip to the controller.
3. **Re-optimisation.** The controller receives the `PortStatus` message, recomputes the best paths and pushes only the rules that changed, adding new rules before removing old ones (make-before-break).
4. **Priority queues.** Emergency flows go to queue 1 (DSCP EF), standard flows to queue 2 and best effort to queue 3. When the surviving links are congested, best-effort traffic is the one that slows down.
5. **Learning.** The Q-router updates its link costs from port statistics every second and moves flows only when the gain is clear (15% hysteresis).

| Disaster | What fails |
|---|---|
| Earthquake | Core switch `s5` and the `s2–s3` link |
| Flood | Two southern links cut, two others lossy (up to 12% loss) |
| Power outage | Both links into the data center's east side |
| Cascade | Four links fail one after another, 1.5 s apart |

## Install and run

You only need Python 3.10 or newer for the dashboard and the built-in emulator. They run on Windows, macOS or Linux.

```powershell
git clone https://github.com/Gyrusk/Disaster-Resilient-Network-Automation.git
cd Disaster-Resilient-Network-Automation
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m uvicorn dashboard.server:app --port 8000
```

On macOS or Linux, use `.venv/bin/` instead of `.venv\Scripts\`.

Open **http://localhost:8000**. Pick a disaster and press **Trigger disaster**, or click any link or switch on the map to break it. **Restore** brings everything back.

### Live mode: real Mininet + OpenFlow (WSL2 or Linux)

The same routing code runs as an os-ken/Ryu controller against Open vSwitch in Mininet.

```bash
# inside Ubuntu on WSL2:  wsl --install -d Ubuntu  (from Windows, once)
bash scripts/setup_wsl.sh      # installs mininet, openvswitch, iperf, os-ken
bash scripts/run_live.sh       # dashboard + controller + mininet
```

Then open http://localhost:8000 in Windows. If the openvswitch kernel module is missing, run `USERSPACE=1 SCALE=0.1 bash scripts/run_live.sh` instead.

## Screens

| Network | Results |
|---|---|
| ![Network](docs/images/network.png) | ![Results](docs/images/results.png) |

**Flow tables** shows the real OpenFlow entries and fast-failover groups on every switch:

![Flow tables](docs/images/flowtables.png)

## Results

The benchmark runs 4 disasters × 4 designs × 3 runs. Use the **Results** tab, or see [docs/benchmark_results.json](docs/benchmark_results.json).

| Design | Recovery | Emergency delivered | Emergency latency |
|---|---|---|---|
| Legacy OSPF (distributed) | 2.79 s | 78.0% | 18.2 ms |
| SDN, reactive controller | 13.7 ms | 91.1% | 19.2 ms |
| **SDN + fast-failover + QoS** | **6.2 ms** | **99.3%** | **8.9 ms** |
| SDN + fast-failover + QoS + Q-learning | 6.0 ms | 99.9% | 9.2 ms |

In the emulator, path computation and learning are measured, while detection timers are modelled (OSPF dead timer 3 s, PortStatus 5–15 ms, fast-failover 0.8–3 ms). The full method, the syllabus mapping and the limitations are in the [project report](docs/REPORT.md).

## Project layout

```
core/          topology, routing + failover compiler, Q-learning, emulator, benchmark
controller/    os-ken / Ryu OpenFlow 1.3 application
mininet/       topology, OVS queues, iperf traffic, disaster agent
dashboard/     FastAPI backend + web UI (index.html, style.css, app.js)
scripts/       run, WSL setup, live mode, screenshot capture
tests/         unit tests: python -m unittest discover tests
docs/          report, architecture diagram, screenshots, results
```

## Course

MCN331TA, Network Automation and Software Defined Networks (M.Tech). The project covers centralized vs distributed control planes and convergence time (Unit I), OpenFlow 1.3 groups and queues (Unit II), API-driven automation (Unit III), carrier and city-scale use cases (Unit IV), and reinforcement-learning routing (Unit V).
