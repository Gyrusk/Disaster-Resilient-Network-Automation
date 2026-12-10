# Brag plan: Disaster Resilient Network (v2, animated)

Format: 1920×1080, 30 fps, 64.8 s (27 bars at 100 BPM, A minor). Everything is animated live in the browser from the real emulator data (`work/gen_data.py` → `work/data.js`), drawn with the same `city.js` as the dashboard, captured frame by frame (`work/capture.js`) and encoded with ffmpeg. The soundtrack and SFX are synthesised on the same beat grid (`work/music.py`).

Tone: polished, calm city-map look, kinetic serif type (Fraunces) over DM Sans.

| Time | Scene | What moves | SFX |
|---|---|---|---|
| 0–4.8 | Hook: "When disaster hits a city, its network goes down with it." | City and grey network draw on; quake at 3.0 s: ripples, shake, s5 and its links turn red, packets freeze | thud 3.0 |
| 4.8–9.6 | Problem | Counter ticks 0 → 2.79 s: traditional routing's recovery time | ticks |
| 9.6–14.4 | Reveal: "Disaster Resilient Network" | Flash, network redraws in blue link by link, nodes pop in, title word by word | |
| 14.4–28.8 | Early warning | Packets through the core; warning card counts down (half speed, labelled); risk-zone ring draws; 9 flows morph onto the ring; impact at 21.6 s; "0 services lost traffic" (vs 11 without warning) | alert, chimes 17.7, thud 21.6, chime 22.4 |
| 28.8–38.4 | Fast-failover | Camera zooms on s1; group card: primary forwarding / backup standby; link s1–s5 snaps at 34.2 s; buckets flip; packet takes the detour; "1–3 ms" | thud 34.2, chime 34.8 |
| 38.4–48 | Flood + Q-learning | River rises (path morph), southern links turn amber; ambulance path moves; 97.3% → 99.8% | whoosh 38.8 |
| 48–54 | Results | Log-scale recovery bars grow, 1378× counter, KPI cards count up | chime 51.1 |
| 54–57.6 | Live mode | "It runs on a real emulated network", tags, terminal types the real live-run log | |
| 57.6–64.8 | Outro | Dusk over the city, "See it coming. Route around it.", repo URL | chimes 58.4 |

Poster (frame 0): the title card at 12.7 s, also saved as `brag.jpg`.
