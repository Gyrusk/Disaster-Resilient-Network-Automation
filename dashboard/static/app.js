/* Disaster Resilient Network - dashboard client */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const fmt = (v, d = 1) => (v == null || isNaN(v) ? "-" : Number(v).toFixed(d));
  const ms = (v) => (v == null ? "-" : v >= 1000 ? fmt(v / 1000, 2) + " s" : fmt(v, v < 10 ? 1 : 0) + " ms");
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const api = (path, body) => fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((r) => r.json());
  const C = { net: "#1d5f8a", red: "#c2412d", amber: "#b7791f", green: "#2e7d4f", ink: "#22282b", ink3: "#8b9396",
    rule: "#e9eae5", std: "#5b8c6e", best: "#c49a5a", soft: "#8fb0c8", violet: "#5a5f9e" };
  const DESIGN_COLOR = { legacy: C.red, reactive: C.amber, failover: C.soft, resilient: C.net, rl: C.violet };
  const DIS_ICON = {
    earthquake: '<path d="M1 9h3l2-6 3 12 2-8 2 4h4" fill="none" stroke="currentColor" stroke-width="1.6"/>',
    flood: '<path d="M1 6c2-2 4-2 6 0s4 2 6 0 3-2 4-1M1 11c2-2 4-2 6 0s4 2 6 0 3-2 4-1" fill="none" stroke="currentColor" stroke-width="1.6"/>',
    power: '<path d="M10 1L4 10h5l-2 7 7-10H9z" fill="currentColor"/>',
    cascade: '<path d="M2 4h4v4H2zM8 8h4v4H8zM14 12h3v4h-3z" fill="currentColor"/>',
  };
  // plain-language versions of core/scenarios.py
  const DIS_PLAIN = {
    earthquake: "The central switch is destroyed and one cable is cut. A 3-second warning comes first.",
    flood: "Water cuts two cables in the south and makes two more unreliable. A 3-second warning comes first.",
    power: "Two cables in the east lose power. A 2-second warning comes first.",
    cascade: "Four cables break one after another, 1.5 s apart. There is no warning.",
  };
  const CLASS_NAME = { critical: "Emergency", standard: "Important", best: "Everyday" };

  let snap = null, meta = null, tab = "city", picked = "earthquake";
  Chart.defaults.font.family = "DM Sans, Segoe UI, sans-serif";
  Chart.defaults.font.size = 12;
  Chart.defaults.color = C.ink3;
  Chart.defaults.plugins.legend.display = false;
  Chart.defaults.plugins.tooltip.backgroundColor = C.ink;
  Chart.defaults.plugins.tooltip.padding = 10;
  Chart.defaults.plugins.tooltip.cornerRadius = 6;
  const grid = { color: C.rule, drawTicks: false };
  const ax = (o = {}) => Object.assign({ grid, border: { display: false }, ticks: { padding: 6 } }, o);

  // ---------------------------------------------------------------- tabs
  document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
  function showTab(t) {
    if (!$("#tab-" + t)) t = "city";
    tab = t;
    history.replaceState(null, "", (t === "city" ? location.pathname : "#" + t) + location.search);
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "tab-" + t));
    if (t === "openflow") refreshOF();
    if (t === "city") fitMap();
  }

  // ---------------------------------------------------------------- intro
  const help = $("#help");
  $("#help-open").addEventListener("click", () => (help.hidden = false));
  $("#help-close").addEventListener("click", () => { help.hidden = true; localStorage.setItem("drna-intro", "1"); });
  help.addEventListener("click", (e) => { if (e.target === help) $("#help-close").click(); });
  if (!localStorage.getItem("drna-intro") && !/nointro/.test(location.search)) help.hidden = false;

  // ---------------------------------------------------------------- city map
  const svg = $("#city");
  const L = City.draw(svg);
  // fit the network (topology frame -40..1040 x -30..710) into the gap between the side panels
  function fitMap() {
    const W = svg.clientWidth, H = svg.clientHeight;
    if (!W || !H) return;
    const side = W > 1100 ? 350 : 12, top = 16, bottom = W > 1100 ? 56 : 16;
    const k = Math.min((W - 2 * side) / 1080, (H - top - bottom) / 740);
    const x0 = 500 - (W / 2) / k, y0 = 340 - (H / 2 - (bottom - top) / 2) / k;
    svg.setAttribute("viewBox", `${x0.toFixed(1)} ${y0.toFixed(1)} ${(W / k).toFixed(1)} ${(H / k).toFixed(1)}`);
  }
  addEventListener("resize", fitMap);
  fitMap();
  const mk = City.mk;
  const linkEls = {}, nodeEls = {};
  let pos = {}, built = false;

  function build(s) {
    s.nodes.forEach((n) => (pos[n.id] = n));
    s.nodes.filter((n) => n.kind === "host").forEach((h) =>
      mk("line", { x1: h.x, y1: h.y, x2: pos[h.switch].x, y2: pos[h.switch].y, stroke: "#8b9590", "stroke-width": 1.6 }, L.access));
    s.links.forEach((l) => {
      const a = pos[l.a], b = pos[l.b];
      const g = mk("g", {}, L.links);
      const line = mk("line", { class: "lnk", x1: a.x, y1: a.y, x2: b.x, y2: b.y }, g);
      const hit = mk("line", { class: "lnk-hit", x1: a.x, y1: a.y, x2: b.x, y2: b.y }, g);
      const title = mk("title", {}, hit);
      hit.addEventListener("click", () => api("/api/toggle", { kind: "link", a: l.a, b: l.b }));
      linkEls[l.id] = { line, title };
    });
    s.nodes.forEach((n) => {
      if (n.kind === "switch") {
        const g = mk("g", { class: "sw", transform: `translate(${n.x},${n.y})` }, L.nodes);
        mk("circle", { r: 15 }, g);
        mk("text", {}, g).textContent = n.id;
        mk("title", {}, g).textContent = `Switch ${n.id} (${n.label}). Click to break or repair it.`;
        g.addEventListener("click", () => api("/api/toggle", { kind: "switch", id: n.id }));
        nodeEls[n.id] = g;
      } else {
        const g = mk("g", { class: "host", transform: `translate(${n.x},${n.y})` }, L.nodes);
        City.glyph(n.icon, g);
        const t = mk("text", { y: 36 }, g); t.textContent = n.label;
        nodeEls[n.id] = g;
      }
    });
    built = true;
  }

  let struckBefore = false, packetPaths = [];
  function renderMap(s) {
    if (!built) build(s);
    const em = new Set(), any = new Set();
    s.flows.forEach((f) => {
      for (let i = 0; i < f.path.length - 1; i++) {
        const k = [f.path[i], f.path[i + 1]].sort().join("|");
        if (f.rate > 0) any.add(k);
        if (f.cls === "critical" && f.rate > 0) em.add(k);
      }
    });
    s.links.forEach((l) => {
      const e = linkEls[l.id]; if (!e) return;
      const k = [l.a, l.b].sort().join("|");
      let stroke = "#9fb3c2", w = 2, dash = "";
      if (!l.up) { stroke = C.red; w = 2; dash = "3 7"; }
      else if (l.degraded) { stroke = C.amber; w = 5; dash = "1 8"; }
      else if (em.has(k)) { stroke = C.net; w = 3.5 + Math.min(l.util, 1) * 3.5; }
      else if (any.has(k)) { stroke = C.soft; w = 2 + Math.min(l.util, 1) * 3; }
      e.line.setAttribute("stroke", stroke);
      e.line.setAttribute("stroke-width", w.toFixed(1));
      e.line.setAttribute("stroke-dasharray", dash);
      e.title.textContent = `Cable ${l.a}-${l.b}: ${Math.round(l.util * 100)}% full` +
        (l.degraded ? `, losing ${Math.round(l.loss * 100)}% of traffic` : "") + (l.up ? ". Click to cut it." : ". Click to repair it.");
    });
    const w = s.warning, pending = w && w.impact_in > 0;
    const zoneSw = new Set();
    if (pending && w.acted && meta) (meta.zoneSwitches[w.zone] || []).forEach((x) => zoneSw.add(x));
    s.nodes.forEach((n) => {
      const g = nodeEls[n.id]; if (!g) return;
      g.classList.toggle("down", !n.up);
      g.classList.toggle("at-risk", zoneSw.has(n.id) && n.up);
    });
    const struck = !!s.scenario && !pending;
    const zone = s.zone && s.zones ? s.zones[s.zone] : null;
    City.setScene(L, {
      flood: struck && s.scenario === "flood", power: struck && s.scenario === "power",
      quake: struck && s.scenario === "earthquake" ? s.epicenter : null, quakeOn: s.scenario === "earthquake",
      zone: zone && s.scenario ? zone : null,
    });
    if (struck && !struckBefore && s.scenario === "earthquake") {
      L.nodes.classList.remove("shake"); void L.nodes.getBBox(); L.nodes.classList.add("shake");
      L.links.classList.add("shake");
      setTimeout(() => { L.nodes.classList.remove("shake"); L.links.classList.remove("shake"); }, 1600);
    }
    struckBefore = struck;
    packetPaths = s.flows.filter((f) => f.cls === "critical" && f.rate > 0 && f.path.length > 1).map((f) => poly(f.path));
    drawFocus();
  }

  const poly = (path) => {
    const pts = path.map((id) => pos[id]); const segs = []; let total = 0;
    for (let i = 0; i < pts.length - 1; i++) { const len = Math.hypot(pts[i + 1].x - pts[i].x, pts[i + 1].y - pts[i].y); segs.push({ a: pts[i], b: pts[i + 1], len }); total += len; }
    return { segs, total };
  };
  const at = (pl, d) => {
    for (const s of pl.segs) { if (d <= s.len) { const k = d / s.len; return [s.a.x + (s.b.x - s.a.x) * k, s.a.y + (s.b.y - s.a.y) * k]; } d -= s.len; }
    const e = pl.segs[pl.segs.length - 1].b; return [e.x, e.y];
  };
  const dots = [];
  (function animate(ts) {
    const want = packetPaths.length * 3;
    while (dots.length < want) dots.push(mk("circle", { class: "pkt", r: 3.6 }, L.pkts));
    dots.forEach((d, i) => {
      if (i >= want) return d.setAttribute("visibility", "hidden");
      const pl = packetPaths[Math.floor(i / 3)];
      const [x, y] = at(pl, ((ts / 1000) * 120 + (i % 3) * pl.total / 3) % pl.total);
      d.setAttribute("cx", x.toFixed(1)); d.setAttribute("cy", y.toFixed(1)); d.setAttribute("visibility", "visible");
    });
    requestAnimationFrame(animate);
  })(0);

  let focus = null;
  function drawFocus() {
    L.focus.innerHTML = "";
    if (!focus || !snap) return;
    const f = snap.flows.find((x) => x.id === focus);
    if (f && f.path.length) mk("polyline", { class: "focus", points: f.path.map((id) => `${pos[id].x},${pos[id].y}`).join(" ") }, L.focus);
  }
  $("#services").addEventListener("mouseover", (e) => { const li = e.target.closest("li"); if (li) { focus = li.dataset.id; drawFocus(); } });
  $("#services").addEventListener("mouseleave", () => { focus = null; drawFocus(); });

  // ---------------------------------------------------------------- panels
  function phase(s) {
    const w = s.warning, pending = !!(w && w.impact_in > 0);
    const sc = meta && s.scenario ? meta.scenarios.find((x) => x.key === s.scenario) : null;
    return { w, pending, sc, struck: !!s.scenario && !pending,
      down: s.flows.filter((f) => f.status === "down"), rec: s.flows.filter((f) => f.status === "recovering") };
  }

  function renderStatus(s) {
    const k = s.kpis, { w, pending, down, rec } = phase(s);
    const label = s.scenario_label || "";
    let badge, head, sub;
    if (s.source === "live-waiting") {
      badge = ["amber", "Waiting"]; head = "Waiting for the controller"; sub = "Start Mininet and the controller in WSL: bash scripts/run_live.sh";
    } else if (pending) {
      badge = ["amber", "Warning"]; head = `${label} in ${fmt(w.impact_in, 0)} s`;
      sub = w.acted ? `${w.label} received. Moving traffic away from the danger area now.` : "Early warning is turned off, so the network just waits for the hit.";
    } else if (down.length) {
      badge = ["red", label || "Failure"]; head = `${plural(down.length, "service")} cut off`;
      sub = down.map((f) => f.name).join(", ") + ". There is no working cable route left to reach them.";
    } else if (rec.length) {
      badge = ["red", label || "Failure"]; head = `Switching ${plural(rec.length, "service")} to a backup route`;
      sub = s.config.mode === "legacy" ? "Old-style OSPF routing needs a few seconds to notice the failure." : "The controller is sending new instructions to the switches.";
    } else if (s.scenario) {
      const n = k.recovered;
      badge = ["red", label]; head = n ? `Recovered in ${ms(k.mean_recovery_ms)}` : "No service lost its connection";
      const broken = `${k.links_down} of ${k.links_total} cables are broken.`;
      sub = n ? `${plural(n, "service")} switched to a backup route. ${broken}`
        : w && w.acted && w.moved ? `The network moved ${plural(w.moved, "service")} away from the danger before the ${label.toLowerCase()} hit. ${broken}`
        : `Every service found another route. ${broken}`;
    } else if (k.links_down) {
      badge = ["amber", "Damaged"]; head = `${plural(k.links_down, "cable")} broken`; sub = "Every service still has a route. Click a red cable to repair it, or press Reset.";
    } else {
      badge = ["green", "Normal"]; head = "Everything is working"; sub = `All ${k.flows_total} services are connected. Pick a disaster below and press Start.`;
    }
    const extra = [s.config.mode === "legacy" ? "old-style OSPF routing" : "", s.config.routing === "qlearning" ? "learning routing" : ""].filter(Boolean).join(" · ");
    $("#st-kicker").innerHTML = `<span class="badge ${badge[0]}">${badge[1]}</span>${extra ? `<span>${extra}</span>` : ""}`;
    $("#st-head").textContent = head;
    $("#st-sub").textContent = sub;
    $("#countdown").hidden = !pending;
    if (pending) $("#cd-num").textContent = fmt(w.impact_in, 1);
  }

  function renderStory(s) {
    const k = s.kpis, { w, pending, sc, struck, down, rec } = phase(s);
    const hasWarn = !!(sc && sc.warning);
    const acted = !!(w && w.acted);
    const step = (state, title, text) => ({ state, title, text });
    let steps;
    if (!s.scenario) {
      steps = [
        step("wait", "Warning arrives", "Sensors spot the disaster a few seconds early."),
        step("wait", "Move traffic to safety", "Traffic is moved off the cables in the danger area."),
        step("wait", "Disaster hits", "Cables and switches in the area break."),
        step("wait", "Backup routes take over", "Anything still hit jumps to a plan B in milliseconds."),
      ];
    } else {
      const s1 = !hasWarn ? step("skip", "No warning", "This disaster comes without any warning.")
        : pending ? step("now", w.label, `Arrived ${fmt(sc.warning.lead, 0)} s before the disaster. ${fmt(w.impact_in, 1)} s to go.`)
        : step("done", w ? w.label : "Warning arrived", `Arrived ${fmt(sc.warning.lead, 0)} s before the disaster.`);
      const s2 = !hasWarn ? step("skip", "Move traffic to safety", "No time to prepare.")
        : !acted ? step("skip", "Move traffic to safety", "Skipped: early warning is turned off.")
        : pending ? step("now", "Moving traffic to safety", `${plural(w.moved || 0, "service")} moved off the danger area so far.`)
        : step("done", "Traffic moved to safety", `${plural(w.moved || 0, "service")} moved before the hit.`);
      const s3 = !struck ? step("wait", `${s.scenario_label} hits`, "Waiting...")
        : step("done", `${s.scenario_label} hit`, `${k.links_down} of ${k.links_total} cables broken.`);
      let s4;
      if (!struck) s4 = step("wait", "Result", "Waiting...");
      else if (down.length) s4 = step("bad", `${plural(down.length, "service")} cut off`, "No cable route is left to reach them.");
      else if (rec.length) s4 = step("now", "Switching to backup routes", `${plural(rec.length, "service")} being rerouted.`);
      else if (k.recovered) s4 = step("good", `Recovered in ${ms(k.mean_recovery_ms)}`, `${plural(k.recovered, "service")} used a backup route. Emergency traffic: ${fmt(k.critical_delivery, 0)}% delivered.`);
      else s4 = step("good", "Nobody lost their connection", `Emergency traffic: ${fmt(k.critical_delivery, 0)}% delivered.`);
      steps = [s1, s2, s3, s4];
    }
    const icon = { wait: "", now: "", done: "&#10003;", skip: "&ndash;", good: "&#10003;", bad: "!" };
    $("#story").innerHTML = steps.map((x, i) => `<li class="${x.state}"><b>${icon[x.state] || i + 1}</b><div><strong>${x.title}</strong><span>${x.text}</span></div></li>`).join("");
  }

  function renderKpis(s) {
    const k = s.kpis, crit = k.critical_delivery;
    const recTxt = k.mean_recovery_ms == null ? (s.scenario && !(s.warning && s.warning.impact_in > 0) ? "none needed" : "-") : ms(k.mean_recovery_ms);
    const [rv, ru] = recTxt.split(" ");
    const items = [
      ["Emergency traffic getting through", fmt(crit, crit >= 99.95 ? 0 : 1), "%", crit < 97 ? "bad" : "good", "wide"],
      ["Services connected", k.flows_ok, `of ${k.flows_total}`, k.flows_ok < k.flows_total ? "bad" : "", ""],
      ["Time to recover", rv, ru || "", k.mean_recovery_ms >= 1000 ? "bad" : "", ""],
    ];
    $("#kpis").innerHTML = items.map(([l, v, u, c, w]) => `<div class="kpi ${c} ${w}"><span>${l}</span><b>${v}<small>${u}</small></b></div>`).join("");
  }

  function renderServices(s) {
    $("#svc-count").textContent = `${s.kpis.flows_ok} of ${s.kpis.flows_total} OK`;
    $("#services").innerHTML = ["critical", "standard", "best"].map((cls) => {
      const fl = s.flows.filter((f) => f.cls === cls);
      if (!fl.length) return "";
      return `<p class="grp"><i class="c-${cls}"></i>${CLASS_NAME[cls]}</p><ul>` + fl.map((f) => {
        const st = f.status === "down" ? ["bad", "cut off"] : f.status === "recovering" ? ["bad", "rerouting"] :
          f.rate < f.demand * 0.97 ? ["slow", "slowed"] : ["", "OK"];
        return `<li data-id="${f.id}"><span>${f.name}</span><em class="${st[0]}">${st[1]}</em></li>`;
      }).join("") + "</ul>";
    }).join("");
  }

  let logKey = "";
  function renderLog(s) {
    const ev = s.events.slice(0, 12), key = ev.map((e) => e.t + e.text).join("|");
    if (key === logKey) return;
    logKey = key;
    $("#log").innerHTML = ev.map((e) => `<li class="${e.kind}"><time>${fmt(e.t)}s</time><span>${e.text}</span></li>`).join("");
  }

  // ---------------------------------------------------------------- controls
  function buildDisasters() {
    $("#disasters").innerHTML = meta.scenarios.map((s) =>
      `<button data-k="${s.key}"><svg width="18" height="18" viewBox="0 0 18 18">${DIS_ICON[s.key] || ""}</svg>${s.label}</button>`).join("");
    $("#disasters").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      picked = b.dataset.k; syncPicked();
    });
    syncPicked();
  }
  const syncPicked = () => {
    document.querySelectorAll("#disasters button").forEach((b) => b.classList.toggle("active", b.dataset.k === picked));
    const sc = meta.scenarios.find((x) => x.key === picked);
    $("#dis-sum").textContent = DIS_PLAIN[picked] || (sc ? sc.summary : "");
  };
  $("#trigger").addEventListener("click", () => api("/api/disaster", { scenario: picked }));
  $("#restore").addEventListener("click", () => api("/api/restore", {}));
  const setCfg = (p) => api("/api/config", p);
  $("#seg-routing").addEventListener("click", (e) => e.target.dataset.v && setCfg({ routing: e.target.dataset.v }));
  $("#seg-mode").addEventListener("click", (e) => e.target.dataset.v && setCfg({ mode: e.target.dataset.v }));
  document.querySelectorAll(".sw-toggle").forEach((b) => b.addEventListener("click", () => setCfg({ [b.dataset.k]: !b.classList.contains("on") })));
  $("#load").addEventListener("input", (e) => ($("#load-val").textContent = e.target.value + "%"));
  $("#load").addEventListener("change", (e) => setCfg({ load: e.target.value / 100 }));
  function syncControls(c) {
    document.querySelectorAll("#seg-routing button").forEach((b) => b.classList.toggle("active", b.dataset.v === c.routing));
    document.querySelectorAll("#seg-mode button").forEach((b) => b.classList.toggle("active", b.dataset.v === c.mode));
    document.querySelectorAll(".sw-toggle").forEach((b) => { b.classList.toggle("on", !!c[b.dataset.k]); b.setAttribute("aria-checked", !!c[b.dataset.k]); });
    if (document.activeElement !== $("#load")) { $("#load").value = Math.round(c.load * 100); $("#load-val").textContent = Math.round(c.load * 100) + "%"; }
  }

  function render(s) {
    snap = s;
    const src = $("#source");
    src.classList.toggle("off", s.source === "live-waiting");
    $("#source-text").textContent = s.source === "live" ? "Live · Mininet + os-ken" : s.source === "live-waiting" ? "Live · waiting" : "Simulation";
    renderMap(s); renderStatus(s); renderStory(s); renderKpis(s); renderServices(s); renderLog(s); syncControls(s.config);
  }
  function connect() {
    const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
    ws.onmessage = (m) => render(JSON.parse(m.data));
    ws.onclose = () => { $("#source").classList.add("off"); $("#source-text").textContent = "Reconnecting"; setTimeout(connect, 1500); };
  }

  // ---------------------------------------------------------------- results
  const charts = {};
  const chart = (id, cfg) => { charts[id] && charts[id].destroy(); charts[id] = new Chart($("#" + id), cfg); };
  $("#morecharts").addEventListener("toggle", () => Object.values(charts).forEach((c) => c.resize()));
  function startBench() {
    pollBench.shown = false;
    $("#res-empty").hidden = true; $("#res-content").hidden = true; $("#res-running").hidden = false;
    api("/api/benchmark", { seeds: 3 }).then(pollBench);
  }
  $("#run-bench").addEventListener("click", startBench);
  $("#rerun").addEventListener("click", startBench);
  function pollBench() {
    api("/api/benchmark").then((b) => {
      if (b.running) {
        $("#res-empty").hidden = true; $("#res-running").hidden = false;
        $("#res-progress").style.width = (b.progress * 100).toFixed(1) + "%";
        $("#res-running-text").textContent = `Running emulated disasters, ${Math.round(b.progress * 100)}%`;
        return setTimeout(pollBench, 300);
      }
      $("#res-running").hidden = true;
      if (b.result) {
        renderResults(b.result, b.seconds);
        if (b.seconds != null && !pollBench.shown) { pollBench.shown = true; if (tab !== "results") toast(`Comparison finished in ${b.seconds} s`, "View", () => showTab("results")); }
      } else $("#res-empty").hidden = false;
    });
  }
  function renderResults(r, secs) {
    $("#res-empty").hidden = true; $("#res-content").hidden = false;
    $("#res-src").textContent = secs != null ? `These numbers come from a fresh run that took ${secs} s.`
      : "These are the saved results from docs/benchmark_results.json.";
    $("#res-kpis").innerHTML = r.kpis.map((k) => `<div><b>${k.value}<small>${k.unit}</small></b><span>${k.label}</span><p>${k.note}</p></div>`).join("");
    const maxRec = Math.log10(Math.max(...r.designs.map((d) => d.recovery_ms || 1)));
    $("#res-table").innerHTML = r.designs.map((d) => `<tr class="${d.key === "resilient" ? "ours" : ""}">
      <td><b style="font-weight:600">${d.label}</b><div class="sub">${d.plain}</div></td>
      <td class="num">${ms(d.recovery_ms)}<span class="bar" style="width:${Math.max(3, 60 * Math.log10(Math.max(d.recovery_ms, 1)) / maxRec)}px;background:${DESIGN_COLOR[d.key]}"></span></td>
      <td class="num">${fmt(d.critical_delivery)}%</td><td class="num">${Math.round(d.disruptions)}</td></tr>`).join("");
    const c = r.charts, names = Object.fromEntries(r.designs.map((d) => [d.key, d.label]));

    $("#t-timeline").textContent = c.timeline.title;
    chart("ch-timeline", { type: "line", data: { datasets: Object.entries(c.timeline.series).map(([k, pts]) => ({
        label: names[k], data: pts.map((p) => ({ x: p.t, y: p.critical })), borderColor: DESIGN_COLOR[k],
        borderWidth: k === "resilient" ? 2.6 : 1.6, borderDash: k === "legacy" ? [5, 4] : [], pointRadius: 0 })) },
      options: { maintainAspectRatio: false, interaction: { mode: "nearest", axis: "x", intersect: false },
        plugins: { legend: { display: true, position: "bottom", labels: { boxWidth: 14, boxHeight: 2 } } },
        scales: { x: ax({ type: "linear", min: -2, max: 8, grid: { display: false }, ticks: { callback: (v) => (v > 0 ? "+" : "") + v + "s" } }), y: ax({ min: 0 }) } } });

    $("#t-heat").textContent = c.heatmap.title;
    const shade = (v) => { const a = Math.max(0, Math.min(1, (v - 60) / 40)); return `background:rgba(29,95,138,${(0.08 + a * a * 0.85).toFixed(2)});color:${a > 0.62 ? "#fff" : C.ink}`; };
    $("#heat").innerHTML = `<div class="ch"></div>` + c.heatmap.cols.map((x) => `<div class="ch">${x}</div>`).join("") +
      c.heatmap.rows.map((row, i) => `<div class="rh">${row.label}</div>` + c.heatmap.values[i].map((v) => `<div style="${shade(v)}">${fmt(v)}</div>`).join("")).join("");

    $("#t-recovery").textContent = c.recovery.title;
    chart("ch-recovery", { type: "bar", data: { labels: c.recovery.labels, datasets: [{ data: c.recovery.values.map((v) => Math.max(v, 0.1)),
        backgroundColor: c.recovery.keys.map((k) => DESIGN_COLOR[k]), borderRadius: 4, barThickness: 18 }] },
      options: { indexAxis: "y", maintainAspectRatio: false, plugins: { tooltip: { callbacks: { label: (x) => ms(x.parsed.x) } } },
        scales: { x: ax({ type: "logarithmic", ticks: { callback: (v) => ([1, 10, 100, 1000].includes(v) ? ms(v) : "") } }), y: ax({ grid: { display: false } }) } } });

    $("#t-dis").textContent = c.disruptions.title;
    chart("ch-dis", { type: "bar", data: { labels: c.disruptions.labels, datasets: Object.entries(c.disruptions.series).map(([k, v]) => ({
        label: names[k], data: v, backgroundColor: DESIGN_COLOR[k], borderRadius: 3, maxBarThickness: 14 })) },
      options: { maintainAspectRatio: false, plugins: { legend: { display: true, position: "bottom", labels: { boxWidth: 10, boxHeight: 10 } } },
        scales: { x: ax({ grid: { display: false } }), y: ax({ beginAtZero: true, ticks: { precision: 0 } }) } } });

    $("#t-stress").textContent = c.stress.title;
    chart("ch-stress", { type: "line", data: { labels: c.stress.loads.map((l) => l + "%"), datasets: Object.entries(c.stress.series).map(([k, v]) => ({
        label: names[k], data: v, borderColor: DESIGN_COLOR[k], backgroundColor: DESIGN_COLOR[k], borderWidth: 2, pointRadius: 3 })) },
      options: { maintainAspectRatio: false, plugins: { legend: { display: true, position: "bottom", labels: { boxWidth: 10, boxHeight: 10 } } },
        scales: { x: ax({ grid: { display: false }, title: { display: true, text: "Offered traffic" } }), y: ax({ suggestedMin: 60, max: 100 }) } } });

    $("#t-learn").textContent = c.learning.title;
    chart("ch-learn", { type: "line", data: { labels: c.learning.episodes, datasets: [
        { label: "Q-learning", data: c.learning.gap, borderColor: C.violet, borderWidth: 2.2, pointRadius: 0, fill: true, backgroundColor: "#5a5f9e1a" },
        { label: "Dijkstra (delay only)", data: c.learning.episodes.map(() => c.learning.dijkstra_gap), borderColor: C.red, borderDash: [5, 4], borderWidth: 1.6, pointRadius: 0 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: true, position: "bottom", labels: { boxWidth: 14, boxHeight: 2 } } },
        scales: { x: ax({ grid: { display: false }, title: { display: true, text: "Training episodes per destination" }, ticks: { maxTicksLimit: 7 } }), y: ax({ min: 0, ticks: { callback: (v) => v + "%" } }) } } });
  }

  // ---------------------------------------------------------------- inside a switch (OpenFlow)
  let ofSel = "s1";
  function buildOFMap() {
    const m = $("#of-map");
    meta.links.forEach(([a, b]) => mk("line", { x1: meta.sw[a].x, y1: meta.sw[a].y, x2: meta.sw[b].x, y2: meta.sw[b].y, "data-l": a + "-" + b }, m));
    Object.entries(meta.sw).forEach(([id, p]) => {
      const g = mk("g", { class: "sw", transform: `translate(${p.x},${p.y})`, "data-id": id }, m);
      mk("circle", { r: 22 }, g); mk("text", {}, g).textContent = id;
      g.addEventListener("click", () => { ofSel = id; refreshOF(); });
    });
  }
  function refreshOF() {
    if (!meta) return;
    api("/api/flowtables").then((all) => {
      const t = all[ofSel];
      document.querySelectorAll("#of-map .sw").forEach((g) => { g.classList.toggle("sel", g.dataset.id === ofSel); g.classList.toggle("down", all[g.dataset.id] && !all[g.dataset.id].up); });
      if (snap) document.querySelectorAll("#of-map line").forEach((l) => { const x = snap.links.find((k) => k.a + "-" + k.b === l.dataset.l || k.b + "-" + k.a === l.dataset.l); l.classList.toggle("down", x && !x.up); });
      if (!t) { $("#of-head").textContent = "No instructions reported yet"; return; }
      $("#of-head").textContent = !t.up ? `Switch ${ofSel} is broken, so it has no instructions`
        : `Switch ${ofSel} has ${plural(t.flows.length, "rule")} and ${plural(t.groups.length, "backup plan")}`;
      $("#dev-dpid").textContent = t.dpid || "";
      $("#dev-name").textContent = `${ofSel} · ${t.label}`;
      const portUp = Object.fromEntries((t.ports || []).map((p) => [p.port, p.up]));
      $("#ports").innerHTML = (t.ports || []).map((p) => `<tr><td class="mono">${p.port}</td><td>${p.peer}</td><td class="num">${fmt(p.tx)}</td><td class="${p.up ? "up" : "down"}">${p.up ? "OK" : "Broken"}</td></tr>`).join("");
      $("#groups").innerHTML = t.groups.length ? t.groups.map((g) => {
        const live = g.buckets.findIndex((b) => portUp[b.watch_port] !== false);
        return `<div class="gitem"><div><b>${g.flow || "Group " + g.group_id}</b><div class="muted mono">group ${g.group_id}</div></div><div>` +
          g.buckets.map((b, i) => `<div class="bucket"><span>${i ? "Backup" : "Main"} route: out of port ${b.watch_port}</span>
            <span class="pill ${portUp[b.watch_port] === false ? "dead" : i === live ? "live" : ""}">${portUp[b.watch_port] === false ? "cable broken" : i === live ? "in use" : "waiting"}</span></div>`).join("") + "</div></div>";
      }).join("") : `<p class="muted">No backup plans here: instant backups are turned off, or no protected route starts at this switch.</p>`;
      $("#flows").innerHTML = t.flows.length ? t.flows.map((e) => `<tr><td>${e.name}<div class="sub">${e.role === "primary" ? "main route" : e.role === "detour" ? "backup route" : e.role}</div></td>
        <td><code>from port ${e.match.in_port}<br>${e.match.ipv4_src} → ${e.match.ipv4_dst}</code></td>
        <td><code>${e.actions.join("<br>")}</code></td><td class="num">${(e.packets || 0).toLocaleString()}</td></tr>`).join("")
        : `<tr><td colspan="4" class="muted">No rules on this switch.</td></tr>`;
    });
  }
  setInterval(() => tab === "openflow" && refreshOF(), 1500);

  // ---------------------------------------------------------------- toast + boot
  let tt;
  function toast(text, action, fn) {
    $("#toast-text").textContent = text; $("#toast-btn").textContent = action;
    $("#toast-btn").onclick = () => { $("#toast").hidden = true; fn(); };
    $("#toast").hidden = false; clearTimeout(tt); tt = setTimeout(() => ($("#toast").hidden = true), 8000);
  }
  api("/api/meta").then((m) => {
    meta = m; buildDisasters(); buildOFMap();
    if (location.hash.length > 1) showTab(location.hash.slice(1));
  });
  connect();
  pollBench.shown = true;
  pollBench();
})();
