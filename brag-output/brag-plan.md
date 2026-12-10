# Brag plan: Resilient Net

**What it is:** A self-healing SDN for disaster response. When links and switches fail, it reroutes in milliseconds and keeps emergency services connected first.
**For:** The SDN course presentation (M.Tech), and anyone who has watched OSPF wait out a dead timer.
**What sets it apart:** Fast-failover groups put the backup path inside every switch; priority queues protect emergency flows; Q-learning avoids links that are damaged but still up.
**Most impressive claim:** 6.2 ms mean recovery, 452x faster than OSPF-style convergence, 99.3% emergency traffic delivered (from the project's own benchmark).
**Visual hook:** A calm wheel network whose core switch turns coral and collapses.
**Real UI shown:** The Network dashboard (normal → earthquake), the events log, and the Results page. They are rebuilt with the project's own `style.css` and real emulator data in `data.js`.
**Tone:** Polished: calm, precise, matching the product's own restrained UI.
**Share caption:** An earthquake takes out the core switch. 11 flows rerouted in 3.1 ms, and every ambulance call still goes through.

**Format:** 1920×1080, 30 fps, 64.8 s. The user asked for at least one minute, so this overrides the 15–25 s default.
**Music:** 100 BPM, A minor (Am, F, C, G); 1 beat = 0.6 s, 1 bar = 2.4 s, 27 bars. Every cut falls on a bar line.

## Storyboard

| # | Bars | Time | Scene | Sound |
|---|---|---|---|---|
| 1 | 0–2 | 0.0–4.8 | Hook: "When disaster strikes, the network is the first thing to break." The wheel map fades in; at 3.0 the core switch s5 fails and its spokes dash coral. | Pad only; low thud on the failure beat |
| 2 | 2–4 | 4.8–9.6 | Problem: "Distributed routing waits for a timer." A big coral counter runs to 2.79 s. | Pad + ticking pulse |
| 3 | 4–6 | 9.6–14.4 | Reveal: the 2×2 logo pops square by square on beats; "Resilient Net, a self-healing SDN for disaster response". | Drums enter |
| 4 | 6–9 | 14.4–21.6 | Real dashboard in its normal state with packets flowing. The cursor glides to **Trigger disaster** and clicks at 21.0. | Full groove; click on beat |
| 5 | 9–13 | 21.6–31.2 | Earthquake: s5 fails and paths reroute around the ring. Events pop in, the headline becomes "Earthquake: 11 flows rerouted in 3.1 ms", and the camera zooms to the event log. | Thud on 21.6, soft chimes on recoveries |
| 6 | 13–16 | 31.2–38.4 | Fast-failover: s1's real group 1 (watch_port 4 primary, 2 backup). The s1–s5 link is cut and the backup bucket lights up. "Backup paths already live inside every switch." | Thud + chime |
| 7 | 16–19 | 38.4–45.6 | QoS: two capacity bars, without and with priority queues; 77.6% → 99.9% emergency delivered in the earthquake. | Groove |
| 8 | 19–22 | 45.6–52.8 | Q-learning: flood map with the lossy s5–s7 link; shortest path 97.3% vs Q-learning path through s4 99.8%; Q-update equation. | Groove |
| 9 | 22–25 | 52.8–60.0 | Results page: KPIs count up (6.2 ms, 452x, 99.3%, 92%) and the comparison table fills in row by row. | Build |
| 10 | 25–27 | 60.0–64.8 | Outro: logo, project name, stack, repository URL. | Groove drops out; pad resolves on A minor |

Transitions dip through the background: old content fades out over the last 0.3 s, then new content fades in, with no crossfade overlap. Scenes 4 and 5 are one continuous shot.

No personal data appears: the sites (Hospital A, Control Room, …) are the project's fictional topology.
