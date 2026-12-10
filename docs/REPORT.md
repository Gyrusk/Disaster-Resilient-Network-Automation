# Disaster Resilient Network Automation

**Course:** MCN331TA, Network Automation and Software Defined Networks (M.Tech, Semester III)
**Component:** Experiential Learning, final submission

---

## 1. Abstract

When a disaster strikes, communication links and switches fail just as hospitals, fire crews and relief camps need the network most. Traditional distributed routing (OSPF) notices a failure only after its dead timer runs out, which takes seconds, and it treats a telemedicine stream the same as residential video. This project builds a **self-healing Software Defined Network** with three parts:

1. **OpenFlow 1.3 fast-failover groups.** Every switch already holds a backup port for each protected hop, so traffic moves onto the backup in milliseconds without waiting for the controller.
2. **Priority queues.** Emergency traffic is marked with DSCP EF and served first when the surviving links are congested.
3. **A Q-learning router** that learns link costs from measured delay, load and loss, and so avoids links that are still up but are damaged.

A live dashboard shows the topology, lets you trigger disasters, and benchmarks the design against OSPF-style routing and a purely reactive SDN controller.

Across four disaster scenarios, the design restored traffic in **6.2 ms on average, 452 times faster than OSPF-style reconvergence (2.79 s)**, and delivered **99.3% of emergency traffic**, compared with 91.1% for reactive SDN and 78.0% for OSPF.

## 2. Problem statement

Design and implement an automated network control system that:

- detects link and switch failures caused by a disaster,
- restores connectivity for critical services faster than distributed routing,
- keeps emergency traffic flowing when the surviving capacity is not enough for everyone, and
- learns to avoid links that are degraded but still up.

## 3. Mapping to the syllabus

| Unit | Topic in the syllabus | Where it appears in this project |
|---|---|---|
| I | Centralized vs distributed control planes, convergence time, high availability | The OSPF-style baseline versus the centralised controller; recovery time is the main metric |
| II | SDN operation, controller, OpenFlow 1.0 to 1.3 (groups, multiple tables, meters, queues) | `controller/resilient_controller.py`: proactive FlowMods, **fast-failover GroupMods**, `set_queue`, PortStatus, port and flow statistics |
| III | SDN via APIs, network automation | Northbound REST and WebSocket API (`dashboard/server.py`); disasters are automated through an agent API |
| IV | SDN in service provider and carrier networks, global network view, consistent policy | Global view of a city-wide network; the same QoS policy compiled into every switch |
| V | AI-enabled SDN, reinforcement learning for routing | `core/qrouter.py`: Q-routing with measured cost |

| Course outcome | How it is shown |
|---|---|
| CO1 | Measured comparison of distributed and centralized recovery |
| CO2 | Working OpenFlow 1.3 controller with groups and queues |
| CO3 | API-driven automation, northbound interface |
| CO4 | Q-learning routing and a carrier-style use case |

## 4. Architecture

![Architecture](architecture.svg)

| Plane | Component | Role |
|---|---|---|
| Application | Dashboard (FastAPI, WebSocket, Chart.js) | Live topology, disaster controls, benchmark |
| Application | Disaster simulator (`core/scenarios.py`, Mininet agent) | Timed failures: switch down, link cut, degraded link |
| Control | Resilient controller (os-ken / Ryu) | Network state, routing, protection, QoS, monitoring |
| Data | 9 Open vSwitch switches in Mininet, or the built-in emulator | Forwarding with flow tables, FF groups, htb queues |

### Topology

The topology is a **wheel**. Eight edge switches form a ring (100 Mbps, 5 ms), and a central core switch `s5` has a 200 Mbps, 2 ms spoke to each of them. In normal operation traffic takes the fast core. The earthquake scenario destroys the core and forces all traffic onto the ring, where capacity is scarce.

Seven sites are attached to the edge switches: Control Room, Hospital A, Hospital B, Fire Station, Relief Camp, Data Center and Residential. Nine flows run between them in three classes:

| Class | DSCP | Queue | Flows |
|---|---|---|---|
| Emergency | 46 (EF) | 1 | Telemedicine video, ambulance dispatch, fire crew radio, relief logistics, emergency coordination |
| Standard | 26 (AF31) | 2 | Patient records sync, supply database |
| Best effort | 0 | 3 | Residential internet, public information site |

## 5. Methods

### 5.1 Proactive paths and per-hop protection

For every flow the controller computes a primary path. For every hop `u → v` on that path it also computes a **detour** from `u` to the destination that avoids the link `u–v` and, if `v` is not the destination, the whole switch `v`. Each detour becomes an OpenFlow **fast-failover group** at `u`:

```
group 3 (type FF):
  bucket 1  watch_port=3  → output:3      primary
  bucket 2  watch_port=7  → output:7      backup
```

When port 3 loses carrier, the switch uses bucket 2 on its own, with no controller round trip. Detour entries further along the path match on `in_port`, so they never clash with the primary entries. The controller then receives the PortStatus message and moves the flows onto the globally best path, adding the new rules before it removes the old ones (make-before-break).

### 5.2 QoS

Every flow entry starts with `set_queue:<class>`. Mininet creates an OVS `linux-htb` QoS on every port with three queues at priorities 0, 1 and 2. In the emulator the same policy is modelled as strict priority sharing of each link.

### 5.3 Q-learning routing

This is the Q-routing formulation by Boyan and Littman. `Q[d][x][y]` is the learned cost of reaching destination `d` from switch `x` through neighbour `y`:

```
Q[d][x][y] ← Q[d][x][y] + α · ( c(x,y) + min_z Q[d][y][z] − Q[d][x][y] )

c(x,y) = delay(x,y) + queueing(utilisation) + 400 ms · loss(x,y)
```

- Settings: α = 0.6, ε-greedy exploration with ε = 0.2, optimistic initial values.
- Training: 300 episodes per destination at start, a 60-episode warm retrain after each topology change, and 40 episodes every second after that.
- Path changes use a 15% hysteresis so that flows do not oscillate between paths.
- In live mode, loss is measured from port statistics: packets sent on one end of a link versus packets received on the other.

Plain Dijkstra only knows the configured delay. In the flood scenario it keeps Hospital B's ambulance dispatch on the short link `s5–s7`, which is losing 12% of its packets. The Q-router moves that flow to `s4–s7`.

### 5.4 Recovery-time model (emulator)

| Design | Detection | Repair |
|---|---|---|
| Legacy OSPF | dead timer, 2 to 3 s (hello 1 s, dead 3 s) | SPF and FIB update, 250 ms |
| SDN reactive | PortStatus, 5 to 15 ms | measured compute time, 2 ms FlowMod RTT, 0.4 ms per switch |
| SDN with fast-failover | loss of carrier at the switch | bucket switchover, 0.8 to 3 ms |

Path computation and Q-learning training times are measured; the detection timers are modelled. In live mode everything is measured on the real Mininet network.

## 6. Results

The benchmark ran 4 disasters × 4 designs × 3 runs in the emulator. The raw data is in `docs/benchmark_results.json`.

| Design | Mean recovery | Emergency delivered | Emergency latency |
|---|---|---|---|
| Legacy OSPF | 2.79 s | 78.0% | 18.2 ms |
| SDN reactive | 13.7 ms | 91.1% | 19.2 ms |
| **SDN + fast-failover + QoS** | **6.2 ms** | **99.3%** | **8.9 ms** |
| SDN + fast-failover + QoS + Q-learning | 6.0 ms | 99.9% | 9.2 ms |

What the results show:

- **Recovery.** Fast-failover groups recover 452 times faster than OSPF and 2.2 times faster than a reactive controller. When a second failure hits a flow's backup path at the same moment, for example in the power outage, recovery falls back to the controller, which takes about 12 ms.
- **Priority queues.** In the earthquake all traffic squeezes onto the 100 Mbps ring. Without queues, emergency delivery drops to 77.6%. With queues it stays at 99.9%, and best-effort traffic absorbs the loss. Emergency latency halves.
- **Q-learning.** In the flood, Q-learning raises emergency delivery from 97.3% to 99.8% by routing around the lossy link. Dijkstra cannot see that loss.

![Results](images/results.png)

## 7. Implementation

| File | Purpose |
|---|---|
| `core/topology.py` | Topology and OpenFlow port numbers, shared by Mininet, the controller and the emulator |
| `core/routing.py` | Dijkstra, per-hop detours, flow and group table compiler |
| `core/qrouter.py` | Q-learning router |
| `core/emulator.py` | Discrete-time emulator with fluid traffic model and priority sharing |
| `core/experiments.py` | Benchmark runner |
| `controller/resilient_controller.py` | os-ken / Ryu OpenFlow 1.3 application |
| `mininet/disaster_topo.py` | Mininet topology, OVS queues, iperf traffic, disaster agent |
| `dashboard/` | FastAPI backend and the web dashboard |
| `tests/test_core.py` | Unit tests |

## 8. Limitations and future work

- Detection and installation times in the emulator are modelled from typical values; they are not measured on hardware.
- Protection covers single failures per hop. Multiple simultaneous failures fall back to controller rerouting. Future work: multi-bucket groups or segment-routing based TI-LFA.
- The controller is a single point of failure. Future work: a distributed controller cluster (ONOS or OpenDaylight) with state replication.
- Q-learning cost weights are hand-tuned. Future work: deep RL (DQN) using traffic-matrix features.

## 9. References

1. T. D. Nadeau and K. Gray, *SDN: Software Defined Networks*, O'Reilly, 2013.
2. P. Goransson and C. Black, *Software Defined Networks: A Comprehensive Approach*, Morgan Kaufmann, 2014.
3. F. Hu (ed.), *Network Innovation through OpenFlow and SDN*, CRC Press, 2014.
4. Open Networking Foundation, *OpenFlow Switch Specification 1.3.5*, 2015.
5. J. A. Boyan and M. L. Littman, "Packet routing in dynamically changing networks: a reinforcement learning approach", NIPS, 1994.
6. S. Sharma et al., "OpenFlow: meeting carrier-grade recovery requirements", *Computer Communications*, 2013.
