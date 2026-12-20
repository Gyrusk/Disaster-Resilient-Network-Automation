# Disaster Resilient Network Automation

An SDN controller for a city network that **sees the disaster coming and routes around it**. When an earthquake warning, flood forecast or grid alert arrives, it moves traffic out of the risk zone before impact. If something still breaks, backup ports that are already installed in the switches take over in milliseconds. Hospitals, fire crews and relief camps get priority throughout.

![Earthquake warning: traffic leaves the risk zone before impact](docs/images/warning.png)

**Demo video (1080p, 65 s):** [brag-output/brag.mp4](brag-output/brag.mp4)

## Highlights

- **Early warning, 0 outages.** In the earthquake, all 9 services leave the fault zone during the 3 s warning window, so none of them lose traffic. Without the warning, the same quake causes 11 outages.
- **2.0 ms recovery** when cables fail without warning (the cascade), using OpenFlow 1.3 fast-failover groups. OSPF-style routing takes 2.78 s in the same disaster.
- **Risk-zone (SRLG) backups.** Backup paths avoid links that share a risk zone with the link they protect, so one disaster cannot take out both.
- **99.3% of emergency traffic delivered** across 4 disasters, thanks to priority queues. Legacy routing delivers 75%.
- **Q-learning routing** learns which links are lossy from measured statistics. In the flood it lifts ambulance traffic from 97.3% to 99.8%.
- **Runs for real.** The same logic runs as an os-ken controller over Mininet and Open vSwitch, with real iperf traffic.

## The dashboard

Four tabs, each answering one question:

| Tab | Question it answers |
|---|---|
| **Overview** | Does it keep emergency calls going? Four "what's new" rows comparing our design with old-style routing. |
| **Live demo** | What happens when a disaster hits? The live city map: pick a disaster and press **Start disaster**, or click any cable or switch to break it. |
| **How it works** | How does the network protect itself? The four defences in plain words, then a live look at the backup routes inside any switch. |
| **Results** | Is it better than the alternatives? One table of all five designs, one chart per disaster, and more charts under "More detail". |

| Overview | Live demo |
|---|---|
| ![Overview](docs/screenshots/ui-overview.jpg) | ![Live demo during the earthquake](docs/screenshots/ui-live-demo.jpg) |
| **How it works** | **Results** |
| ![How it works: inside a switch](docs/screenshots/ui-how-it-works.jpg) | ![Results](docs/screenshots/ui-results.jpg) |

What changed in the redesign (branch `ui-v2`):

- **Four tabs instead of three tabs plus a pop-up.** The "What is this?" pop-up became the Overview page; "Inside a switch" moved into How it works.
- **One message per page:** a big claim, a short explanation, one figure or interaction, then details behind "+" links.
- **Settings, the service list and the event log are folded away** on the Live demo, so the map and the status come first.
- **Plain names everywhere:** "Old-style routing", "Basic controller", "Controller with backups", "Our design" and "Our design + learning" replace the internal design names, with the same colour for each design on every chart.
- **Fewer, honest numbers.** The headline tiles were removed, including "1378× faster", which compared averages over different disasters. Every number on screen is read from the backend or the saved benchmark; recovery is compared in the one disaster where all designs had outages.
- **New look:** design tokens in `dashboard/static/tokens.css`, Hanken Grotesk and JetBrains Mono, one blue accent and red only for broken things, thin rules instead of cards, a sliding tab underline, fade-in on scroll (off when the browser asks for reduced motion), and a menu button on phones.
- The backend and API are unchanged.

New to the project? Read the [project guide (PDF)](docs/Disaster_Resilient_Network_Automation_Project_Guide.pdf).

| After the earthquake | Flood with Q-learning |
|---|---|
| ![Earthquake](docs/images/earthquake.png) | ![Flood](docs/images/flood.png) |

## How it works

![Architecture](docs/architecture.svg)

1. **Proactive paths.** The controller installs a path for each of 9 service flows across a 9-switch "wheel" network: a core switch plus a ring of edge switches.
2. **Risk zones.** The city map defines three zones that share a risk (shared risk link groups): the central fault line, the southern floodplain and the east power substation. Each link and switch knows which zones it is in.
3. **Backups already in the switches.** For every hop, the controller compiles a detour into an OpenFlow *fast-failover group*. The detour avoids that link, the next switch and, where possible, anything in the same risk zone. When a port goes down, the switch moves to the backup on its own, with no round trip to the controller.
4. **Early warning.** A warning (seismic alert, flood forecast, grid alert) marks its zone as risky. Risky links get a 200 ms cost penalty, and the controller moves flows out of the zone make-before-break: new rules first, then old rules removed. The disaster hits `lead` seconds later.
5. **Priority queues.** Emergency flows go to queue 1 (DSCP EF), standard flows to queue 2 and best effort to queue 3. When the surviving links are congested, best-effort traffic is the one that slows down.
6. **Learning.** The Q-router updates its link costs from port statistics every second (delay + queueing + loss + risk) and moves a flow only when the gain is clear (15% hysteresis).

| Disaster | Warning | What fails |
|---|---|---|
| Earthquake | Seismic early warning, 3 s | Core switch `s5` and the `s2–s3` link |
| Flood | Flood forecast, 3 s | Two southern links cut, two others lossy (up to 12% loss) |
| Power outage | Grid instability alert, 2 s | Links on the east substation's side |
| Cascade | none | Four links fail one after another, 1.5 s apart |

## Quick start (plug and play)

You only need **Python 3.10 or newer** and an internet connection for the first run. No Mininet, WSL or admin rights: the dashboard runs a built-in emulator on Windows, macOS or Linux.

**Windows (PowerShell):**

```powershell
git clone https://github.com/Gyrusk/Disaster-Resilient-Network-Automation.git
cd Disaster-Resilient-Network-Automation
powershell -ExecutionPolicy Bypass -File scripts\run_dashboard.ps1
```

**macOS / Linux:**

```bash
git clone https://github.com/Gyrusk/Disaster-Resilient-Network-Automation.git
cd Disaster-Resilient-Network-Automation
bash scripts/run_dashboard.sh
```

The first run creates `.venv` and installs the requirements (about a minute), then opens **http://localhost:8000**. Later runs start straight away. Press **Ctrl+C** to stop. If port 8000 is busy, pass another one: `-Port 8001` on Windows, `bash scripts/run_dashboard.sh 8001` elsewhere.

**Using Claude Code?** Just say: *"Clone https://github.com/Gyrusk/Disaster-Resilient-Network-Automation and run the demo."* [CLAUDE.md](CLAUDE.md) tells it how.

**Demo in two minutes:** on **Live demo**, pick **Earthquake** and press **Start disaster**: traffic leaves the danger area during the warning and nothing is cut. Then open **Change the network**, turn **Early warning** off and run it again to see the backups take over instead. **Reset** brings everything back.

<details><summary>Manual install (without the script)</summary>

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m uvicorn dashboard.server:app --port 8000
```

On macOS or Linux, use `.venv/bin/` instead of `.venv\Scripts\`.
</details>

### Emulator or live mode: where the traffic comes from

- **Emulator (default).** A Python model of the network: link capacities, queues, delay and loss. Traffic is computed, not sent. It is fast and runs anywhere, and the benchmark uses it.
- **Live mode.** A real emulated network: Mininet creates the hosts and Open vSwitch switches, `iperf` sends real UDP traffic for all 9 services, and OVS `linux-htb` queues enforce the priorities. The os-ken controller talks OpenFlow 1.3 to the switches and measures delivered traffic from flow counters. Disasters bring real interfaces down.

![Live mode: Mininet + os-ken during the earthquake](docs/images/live.png)

### Live mode (WSL2 or Linux)

From Windows, install Ubuntu once with `wsl --install -d Ubuntu-24.04`. Then, inside Ubuntu, in the project folder:

```bash
bash scripts/setup_wsl.sh                 # mininet, openvswitch, iperf, os-ken (once)
bash scripts/run_live.sh                  # dashboard + controller + mininet
```

Open http://localhost:8000 in Windows; the badge says **Live · Mininet + os-ken**. Options:

```bash
SCALE=0.2 bash scripts/run_live.sh     # lighter traffic for slow laptops
USERSPACE=1 bash scripts/run_live.sh   # if the openvswitch kernel module is missing
NOCLI=1 bash scripts/run_live.sh       # no Mininet CLI (run headless)
bash scripts/live_check.sh                     # print flows, rates and the controller log
sudo bash scripts/stop_live.sh                 # stop everything
```

A live run of the earthquake (scale 0.2): the warning moved all 9 flows onto the outer ring before impact, emergency delivery stayed at 100%, and residential traffic dropped to 34 of 90 Mbps because the priority queues served emergency traffic first. In the cascade, measured controller reroutes took 2.2 to 3.2 ms.

## Results

The benchmark runs 4 disasters × 5 designs × 3 runs, plus a load stress test and a Q-learning curve. Use the **Results** tab, or see [docs/benchmark_results.json](docs/benchmark_results.json).

| Design | Recovery | Emergency delivered | Emergency latency | Service outages |
|---|---|---|---|---|
| Legacy OSPF | 2.79 s | 75.2% | 18.0 ms | 20 |
| SDN, reactive controller | 13.7 ms | 91.1% | 19.2 ms | 20 |
| SDN + fast-failover + QoS | 6.2 ms | 99.3% | 8.9 ms | 20 |
| **Resilient (ours): + risk zones + early warning** | **2.0 ms** | **99.3%** | **9.2 ms** | **4** |
| Resilient + Q-learning | 2.0 ms | 99.9% | 9.5 ms | 4 |

The 4 remaining outages are all in the cascade, which has no warning. Under 160% load, priority queues keep emergency delivery at 100% while the reactive design falls to 67%.

In the emulator, path computation and learning are timed for real, while detection timers are modelled (OSPF dead timer 2–3 s, PortStatus 5–15 ms, fast-failover 1–3 ms). The full method, the syllabus mapping and the limitations are in the [project report](docs/REPORT.md).

## Project layout

```
core/          topology + risk zones, routing + failover compiler, Q-learning, emulator, benchmark
controller/    os-ken / Ryu OpenFlow 1.3 application and its launcher
mininet/       topology, OVS queues, iperf traffic, disaster agent
dashboard/     FastAPI backend + web UI (index.html, style.css, city.js, app.js)
scripts/       WSL setup, live mode, health check, screenshot capture
tests/         unit tests: python -m unittest discover tests
docs/          report, architecture diagram, screenshots, results
brag-output/   demo video
```

## Course

MCN331TA, Network Automation and Software Defined Networks (M.Tech). The project covers centralized vs distributed control planes and convergence time (Unit I), OpenFlow 1.3 groups and queues (Unit II), API-driven automation (Unit III), carrier and city-scale use cases with shared risk link groups (Unit IV), and reinforcement-learning routing (Unit V).
