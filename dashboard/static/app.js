/* Disaster Resilient Network Automation - dashboard client */
(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const SVGNS = "http://www.w3.org/2000/svg";
  const fmt = (v, d = 1) => (v == null || isNaN(v) ? "-" : Number(v).toFixed(d));
  const CLASS_LABEL = { critical: "Emergency", standard: "Standard", best: "Best effort" };

  let snap = null;
  let meta = null;
  let focusFlow = null;
  let currentTab = "network";
  let tableSwitch = "s1";

  // ---------------------------------------------------------------- api
  const api = (path, body) =>
    fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }).then((r) => r.json());

  // ---------------------------------------------------------------- Chart.js loader
  let chartReady = null;
  function loadChart() {
    if (chartReady) return chartReady;
    const sources = ["/static/vendor/chart.umd.min.js",
      "https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"];
    chartReady = new Promise((resolve) => {
      const tryNext = (i) => {
        if (i >= sources.length) return resolve(false);
        const s = document.createElement("script");
        s.src = sources[i];
        s.onload = () => resolve(true);
        s.onerror = () => { s.remove(); tryNext(i + 1); };
        document.head.appendChild(s);
      };
      tryNext(0);
    }).then((ok) => {
      if (ok) {
        Chart.defaults.font.family = css("--font");
        Chart.defaults.font.size = 12;
        Chart.defaults.color = css("--muted");
        Chart.defaults.plugins.legend.position = "bottom";
        Chart.defaults.plugins.legend.labels.boxWidth = 8;
        Chart.defaults.plugins.legend.labels.boxHeight = 8;
        Chart.defaults.plugins.legend.labels.usePointStyle = true;
        Chart.defaults.plugins.legend.labels.padding = 16;
        Chart.defaults.plugins.tooltip.backgroundColor = "#ffffff";
        Chart.defaults.plugins.tooltip.titleColor = css("--text");
        Chart.defaults.plugins.tooltip.bodyColor = css("--text");
        Chart.defaults.plugins.tooltip.borderColor = css("--line");
        Chart.defaults.plugins.tooltip.borderWidth = 1;
        Chart.defaults.plugins.tooltip.padding = 10;
        Chart.defaults.plugins.tooltip.boxPadding = 4;
        Chart.defaults.plugins.tooltip.usePointStyle = true;
      }
      return ok;
    });
    return chartReady;
  }
  const axis = (extra = {}) => Object.assign({
    grid: { color: css("--grid"), drawTicks: false }, border: { display: false },
    ticks: { padding: 8, color: css("--muted") },
  }, extra);

  // ---------------------------------------------------------------- tabs
  document.querySelectorAll(".tabs button").forEach((b) =>
    b.addEventListener("click", () => showTab(b.dataset.tab)));
  function showTab(tab) {
    if (!document.getElementById("tab-" + tab)) tab = "network";
    currentTab = tab;
    history.replaceState(null, "", tab === "network" ? location.pathname : "#" + tab);
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "tab-" + tab));
    if (tab === "tables") refreshTables();
    if (tab === "results") resizeCharts();
  }

  // ---------------------------------------------------------------- map
  const map = $("#map");
  const el = (tag, attrs = {}, parent) => {
    const n = document.createElementNS(SVGNS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  };
  const gAcc = el("g", {}, map), gLinks = el("g", {}, map), gFocus = el("g", {}, map),
    gPkts = el("g", {}, map), gNodes = el("g", {}, map);
  const linkEls = {}, nodeEls = {};
  let pos = {};

  function buildMap(s) {
    pos = {};
    s.nodes.forEach((n) => (pos[n.id] = n));
    s.nodes.filter((n) => n.kind === "host").forEach((h) => {
      const sw = pos[h.switch];
      el("line", { class: "acc", x1: h.x, y1: h.y, x2: sw.x, y2: sw.y }, gAcc);
    });
    s.links.forEach((l) => {
      const a = pos[l.a], b = pos[l.b];
      const g = el("g", {}, gLinks);
      const hit = el("line", { class: "lnk-hit", x1: a.x, y1: a.y, x2: b.x, y2: b.y }, g);
      const line = el("line", { class: "lnk", x1: a.x, y1: a.y, x2: b.x, y2: b.y }, g);
      const title = el("title", {}, hit);
      hit.addEventListener("click", () => api("/api/toggle", { kind: "link", a: l.a, b: l.b }));
      linkEls[l.id] = { line, title };
    });
    s.nodes.forEach((n) => {
      if (n.kind === "switch") {
        const g = el("g", { class: "sw", transform: `translate(${n.x},${n.y})` }, gNodes);
        el("circle", { r: 18 }, g);
        el("text", {}, g).textContent = n.id;
        el("title", {}, g).textContent = `${n.id} ${n.label}. Click to fail or repair.`;
        g.addEventListener("click", () => api("/api/toggle", { kind: "switch", id: n.id }));
        nodeEls[n.id] = g;
      } else {
        const w = n.label.length * 7.4 + 28;
        const g = el("g", { class: "host", transform: `translate(${n.x},${n.y})` }, gNodes);
        el("rect", { x: -w / 2, y: -15, width: w, height: 30, rx: 10 }, g);
        el("text", {}, g).textContent = n.label;
        el("title", {}, g).textContent = `${n.label} ${n.ip}`;
        nodeEls[n.id] = g;
      }
    });
  }

  function renderMap(s) {
    if (!Object.keys(linkEls).length) buildMap(s);
    const emergencyHops = new Set();
    s.flows.forEach((f) => {
      if (f.cls !== "critical" || f.rate <= 0) return;
      for (let i = 0; i < f.path.length - 1; i++) emergencyHops.add([f.path[i], f.path[i + 1]].sort().join("|"));
    });
    s.links.forEach((l) => {
      const e = linkEls[l.id];
      if (!e) return;
      const key = [l.a, l.b].sort().join("|");
      let stroke = css("--link"), dash = "", width = 1.6 + Math.min(l.util, 1) * 5;
      if (!l.up) { stroke = css("--warn"); dash = "6 7"; width = 2; }
      else if (l.degraded) { stroke = css("--p5"); dash = "1 6"; width = Math.max(width, 3.2); }
      else if (emergencyHops.has(key)) stroke = css("--p1");
      e.line.setAttribute("stroke", stroke);
      e.line.setAttribute("stroke-width", width.toFixed(2));
      e.line.setAttribute("stroke-dasharray", dash);
      e.title.textContent = `${l.a}-${l.b}  ${l.bw} Mbps, ${Math.round(l.util * 100)}% load` +
        (l.degraded ? `, ${Math.round(l.loss * 100)}% loss` : "") +
        (l.up ? ". Click to cut." : ". Click to repair.");
    });
    s.nodes.forEach((n) => nodeEls[n.id] && nodeEls[n.id].classList.toggle("down", !n.up));
    drawFocus();
    packetPaths = s.flows.filter((f) => f.cls === "critical" && f.rate > 0 && f.path.length > 1)
      .map((f) => polyline(f.path));
  }

  function polyline(path) {
    const pts = path.map((id) => pos[id]);
    const segs = [];
    let total = 0;
    for (let i = 0; i < pts.length - 1; i++) {
      const len = Math.hypot(pts[i + 1].x - pts[i].x, pts[i + 1].y - pts[i].y);
      segs.push({ a: pts[i], b: pts[i + 1], len });
      total += len;
    }
    return { segs, total };
  }
  function pointAt(pl, d) {
    for (const s of pl.segs) {
      if (d <= s.len) { const k = d / s.len; return [s.a.x + (s.b.x - s.a.x) * k, s.a.y + (s.b.y - s.a.y) * k]; }
      d -= s.len;
    }
    const last = pl.segs[pl.segs.length - 1].b;
    return [last.x, last.y];
  }

  // subtle packet dots along emergency paths
  let packetPaths = [];
  const dots = [];
  function animate(ts) {
    const want = packetPaths.length * 2;
    while (dots.length < want) dots.push(el("circle", { class: "pkt", r: 3 }, gPkts));
    dots.forEach((d, i) => {
      if (i >= want) { d.setAttribute("visibility", "hidden"); return; }
      const pl = packetPaths[Math.floor(i / 2)];
      const speed = 90; // px per second
      const off = (i % 2) * pl.total / 2;
      const [x, y] = pointAt(pl, ((ts / 1000) * speed + off) % pl.total);
      d.setAttribute("cx", x.toFixed(1));
      d.setAttribute("cy", y.toFixed(1));
      d.setAttribute("visibility", "visible");
    });
    requestAnimationFrame(animate);
  }
  requestAnimationFrame(animate);

  function drawFocus() {
    gFocus.innerHTML = "";
    map.classList.toggle("focusing", !!focusFlow);
    if (!focusFlow || !snap) return;
    const f = snap.flows.find((x) => x.id === focusFlow);
    if (!f || !f.path.length) return;
    el("polyline", { class: "focus-path", points: f.path.map((id) => `${pos[id].x},${pos[id].y}`).join(" ") }, gFocus);
  }

  // ---------------------------------------------------------------- side column
  function renderSide(s) {
    const k = s.kpis;
    const crit = k.critical_delivery;
    const rows = [
      ["Emergency traffic delivered", `${fmt(crit, crit >= 99.95 ? 0 : 1)}%`, "big" + (crit < 95 ? " warn" : "")],
      ["Recovery time", k.mean_recovery_ms == null ? "-" :
        k.mean_recovery_ms >= 1000 ? `${fmt(k.mean_recovery_ms / 1000, 1)} s` : `${fmt(k.mean_recovery_ms)} ms`],
      ["Emergency latency", k.critical_latency == null ? "-" : `${fmt(k.critical_latency)} ms`],
      ["Services working", `${k.flows_ok} of ${k.flows_total}`, k.flows_ok < k.flows_total ? "warn" : ""],
      ["Links down", `${k.links_down} of ${k.links_total}`, k.links_down ? "warn" : ""],
    ];
    $("#figures").innerHTML = rows.map(([t, v, c]) =>
      `<div class="${c || ""}"><dt>${t}</dt><dd>${v}</dd></div>`).join("");

    $("#flow-list").innerHTML = s.flows.map((f) => {
      const state = f.status === "down" ? `<span class="bad">No path</span>` :
        f.status === "recovering" ? `<span class="bad">Rerouting</span>` :
        f.rate < f.demand * 0.97 ? `<span class="slow">Slowed</span>` : "Working";
      return `<li data-id="${f.id}"><div class="flow-row"><span class="dot c-${f.cls}"></span>
        <span class="name">${f.name}</span><span class="val">${state}</span></div></li>`;
    }).join("");

    $("#event-list").innerHTML = s.events.slice(0, 8).map((e) =>
      `<li class="${e.kind}"><time>${fmt(e.t)}s</time><span>${e.text}</span></li>`).join("");
  }
  $("#flow-list").addEventListener("mouseover", (e) => {
    const li = e.target.closest("li");
    if (li && li.dataset.id !== focusFlow) { focusFlow = li.dataset.id; drawFocus(); }
  });
  $("#flow-list").addEventListener("mouseleave", () => { focusFlow = null; drawFocus(); });

  // ---------------------------------------------------------------- headline
  function renderHeadline(s) {
    const k = s.kpis;
    const src = s.source === "emulator" ? "Emulator" : s.source === "live" ? "Live Mininet" : "Live mode";
    const cfg = s.config || {};
    $("#net-eyebrow").textContent = s.source === "live-waiting" ? "Live mode, waiting for the controller" :
      `${src}, ${cfg.mode === "legacy" ? "legacy OSPF" : "SDN"} control plane, ${cfg.routing === "qlearning" ? "Q-learning" : "shortest-path"} routing`;
    let h, sub = "";
    const down = s.flows.filter((f) => f.status === "down");
    const recovering = s.flows.filter((f) => f.status === "recovering");
    if (s.source === "live-waiting") {
      h = "Waiting for the controller to report in";
      sub = "Start Mininet and the controller in WSL, see the README.";
    } else if (down.length) {
      h = `${down.length} flow${down.length > 1 ? "s have" : " has"} no path left: ${down.map((f) => f.name).join(", ")}`;
      sub = `Emergency traffic ${fmt(k.critical_delivery)}% delivered. Restore the network or repair a link.`;
    } else if (recovering.length) {
      h = `${recovering.length} flow${recovering.length > 1 ? "s are" : " is"} recovering after the failure`;
      sub = cfg.mode === "legacy" ? "Distributed routing waits for dead timers before it reconverges." : "";
    } else if (s.scenario && k.recovered) {
      const ms = k.mean_recovery_ms;
      const t = ms >= 1000 ? `${fmt(ms / 1000, 2)} s` : `${fmt(ms)} ms`;
      h = `${s.scenario_label.split(",")[0]}: ${k.recovered} flow${k.recovered > 1 ? "s" : ""} rerouted in ${t} on average`;
      sub = `Emergency traffic ${fmt(k.critical_delivery, k.critical_delivery >= 99.95 ? 0 : 1)}% delivered with ${k.links_down} of ${k.links_total} links down.`;
    } else if (k.links_down) {
      h = `${k.links_down} link${k.links_down > 1 ? "s" : ""} down, every flow still has a path`;
      sub = `Emergency traffic ${fmt(k.critical_delivery, k.critical_delivery >= 99.95 ? 0 : 1)}% delivered.`;
    } else {
      h = `All ${k.flows_total} flows are on their best paths`;
      sub = "Pick a disaster below, or click any link or switch to break it.";
    }
    $("#net-headline").textContent = h;
    $("#net-subline").textContent = sub;
  }

  // ---------------------------------------------------------------- controls
  function syncControls(cfg) {
    if (!cfg) return;
    document.querySelectorAll("#seg-routing button").forEach((b) => b.classList.toggle("active", b.dataset.v === cfg.routing));
    document.querySelectorAll("#seg-mode button").forEach((b) => b.classList.toggle("active", b.dataset.v === cfg.mode));
    $("#opt-ff").classList.toggle("on", !!cfg.fast_failover);
    $("#opt-qos").classList.toggle("on", !!cfg.qos);
    $("#opt-ff").setAttribute("aria-checked", !!cfg.fast_failover);
    $("#opt-qos").setAttribute("aria-checked", !!cfg.qos);
    if (document.activeElement !== $("#load")) {
      $("#load").value = Math.round(cfg.load * 100);
      $("#load-val").textContent = Math.round(cfg.load * 100) + "%";
    }
  }
  const setCfg = (patch) => api("/api/config", patch).then((r) => r.config && syncControls(r.config));
  $("#seg-routing").addEventListener("click", (e) => e.target.dataset.v && setCfg({ routing: e.target.dataset.v }));
  $("#seg-mode").addEventListener("click", (e) => e.target.dataset.v && setCfg({ mode: e.target.dataset.v }));
  $("#opt-ff").addEventListener("click", () => setCfg({ fast_failover: !$("#opt-ff").classList.contains("on") }));
  $("#opt-qos").addEventListener("click", () => setCfg({ qos: !$("#opt-qos").classList.contains("on") }));
  $("#load").addEventListener("input", (e) => ($("#load-val").textContent = e.target.value + "%"));
  $("#load").addEventListener("change", (e) => setCfg({ load: e.target.value / 100 }));
  $("#trigger").addEventListener("click", () => api("/api/disaster", { scenario: $("#scenario").value }));
  $("#restore").addEventListener("click", () => api("/api/restore", {}));
  $("#options-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    const p = $("#options");
    p.hidden = !p.hidden;
    $("#options-btn").setAttribute("aria-expanded", !p.hidden);
  });
  document.addEventListener("click", (e) => {
    if (!$("#options").hidden && !e.target.closest("#options")) $("#options").hidden = true;
  });

  // ---------------------------------------------------------------- render loop
  function render(s) {
    snap = s;
    renderMap(s);
    renderHeadline(s);
    renderSide(s);
    syncControls(s.config);
  }

  function connect() {
    const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
    ws.onmessage = (m) => render(JSON.parse(m.data));
    ws.onclose = () => {
      $("#net-eyebrow").textContent = "Disconnected, retrying";
      setTimeout(connect, 1500);
    };
  }

  // ---------------------------------------------------------------- flow tables
  function buildSwitchSeg() {
    const seg = $("#seg-switch");
    seg.innerHTML = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9"]
      .map((s) => `<button data-v="${s}" class="${s === tableSwitch ? "active" : ""}">${s}</button>`).join("");
    seg.addEventListener("click", (e) => {
      if (!e.target.dataset.v) return;
      tableSwitch = e.target.dataset.v;
      seg.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.v === tableSwitch));
      refreshTables();
    });
  }
  const ipName = {};
  function refreshTables() {
    if (snap) snap.nodes.filter((n) => n.kind === "host").forEach((n) => (ipName[n.ip] = n.label));
    api("/api/flowtables").then((all) => {
      const t = all[tableSwitch];
      if (!t) { $("#ft-headline").textContent = "No tables reported yet"; return; }
      const nGroups = t.groups.length;
      $("#ft-headline").textContent = !t.up ? `${tableSwitch} is down; its rules are gone until it recovers` :
        `${tableSwitch} (${t.label}) holds ${t.flows.length} flow entr${t.flows.length === 1 ? "y" : "ies"}` +
        (nGroups ? ` and ${nGroups} fast-failover group${nGroups > 1 ? "s" : ""}` : "");
      $("#ft-body").innerHTML = t.flows.length ? t.flows.map((e) => {
        const m = e.match;
        return `<tr><td>${e.priority}<div class="role">${e.role}</div></td>
          <td><code>in_port=${m.in_port}<br>${m.ipv4_src} &rarr; ${m.ipv4_dst}</code></td>
          <td><code>${e.actions.join("<br>")}</code></td>
          <td class="hide-sm">${e.name}<div class="role">${CLASS_LABEL[e.cls]}</div></td>
          <td class="num">${(e.packets || 0).toLocaleString()}</td></tr>`;
      }).join("") : `<tr><td colspan="5" class="muted">No entries on this switch.</td></tr>`;
      $("#ft-groups").innerHTML = nGroups ? t.groups.map((g) =>
        `<li><code>group ${g.group_id}</code> ${g.flow ? `<span class="muted">(${g.flow})</span>` : ""}: ` +
        g.buckets.map((b, i) => `${i ? "backup" : "primary"} <code>watch_port=${b.watch_port} &rarr; ${b.actions.join(",")}</code>`).join(", then ") +
        "</li>").join("") : `<li class="muted">None. Fast-failover is off, or this switch is not upstream of a protected hop.</li>`;
    });
  }
  setInterval(() => currentTab === "tables" && refreshTables(), 1500);

  // ---------------------------------------------------------------- results
  const APPROACH_COLOR = { legacy: "--p3", reactive: "--p5", resilient: "--p1", rl: "--p4" };
  const resultCharts = {};
  function resizeCharts() { Object.values(resultCharts).forEach((c) => c.resize()); }

  function startBench() {
    pollBench.shown = false;
    $("#res-empty").hidden = true;
    $("#res-running").hidden = false;
    $("#res-progress").style.width = "0%";
    api("/api/benchmark", { seeds: 3 }).then(pollBench);
  }
  $("#run-bench").addEventListener("click", startBench);
  $("#rerun-bench").addEventListener("click", startBench);

  function pollBench() {
    api("/api/benchmark").then((b) => {
      if (b.running) {
        $("#res-empty").hidden = true;
        $("#res-running").hidden = false;
        $("#res-progress").style.width = (b.progress * 100).toFixed(1) + "%";
        setTimeout(pollBench, 250);
        return;
      }
      $("#res-running").hidden = true;
      if (b.result) {
        renderResults(b.result, b.seconds);
        if (b.seconds != null && !pollBench.shown) {
          pollBench.shown = true;
          if (currentTab !== "results") toast(`Benchmark finished in ${b.seconds} s`, "View results", () => showTab("results"));
        }
      } else {
        $("#res-empty").hidden = false;
      }
    });
  }
  async function renderResults(r, seconds) {
    $("#res-empty").hidden = true;
    $("#res-content").hidden = false;
    $("#res-eyebrow").textContent = `Benchmark, ${r.scenarios.length} disasters, ${r.approaches.length} designs, 3 runs each` +
      (seconds != null ? `, finished in ${seconds} s` : "");
    $("#res-headline").textContent = r.headline;
    $("#res-kpis").innerHTML = r.kpis.map((k) =>
      `<div class="kpi"><div class="v">${k.value}<small>${k.unit}</small></div><div class="l">${k.label}</div><div class="n">${k.note}</div></div>`).join("");
    const ms = (v) => (v >= 1000 ? `${fmt(v / 1000, 2)} s` : `${fmt(v, 1)} ms`);
    $("#res-table").innerHTML = r.designs.map((d) =>
      `<tr class="${d.key === "resilient" ? "ours" : ""}"><td>${d.label}<div class="role">${d.plain}</div></td>
        <td class="num">${ms(d.recovery_ms)}</td><td class="num">${fmt(d.critical_delivery, 1)}%</td>
        <td class="num hide-sm">${fmt(d.critical_latency, 1)} ms</td></tr>`).join("");
    if (!(await loadChart())) return;
    const c = r.charts;
    $("#ch-delivery-t").textContent = c.delivery.title;
    resultCharts["ch-delivery"] && resultCharts["ch-delivery"].destroy();
    resultCharts["ch-delivery"] = new Chart($("#ch-delivery"), {
      type: "bar",
      data: {
        labels: c.delivery.labels,
        datasets: r.approaches.map((a) => ({
          label: a.label, data: c.delivery.series[a.key], backgroundColor: css(APPROACH_COLOR[a.key]),
          borderRadius: 4, borderSkipped: false, maxBarThickness: 20,
        })),
      },
      options: {
        maintainAspectRatio: false, animation: { duration: 200 },
        scales: { x: axis({ grid: { display: false } }),
          y: axis({ suggestedMin: 40, max: 100, title: { display: true, text: "Emergency traffic delivered, %", color: css("--muted") } }) },
        plugins: { tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${fmt(ctx.parsed.y)}%` } } },
      },
    });

    $("#ch-timeline-t").textContent = c.timeline.title;
    resultCharts["ch-timeline"] && resultCharts["ch-timeline"].destroy();
    const tl = c.timeline.series;
    const names = { legacy: "Legacy OSPF", reactive: "SDN reactive", resilient: "SDN + failover + QoS" };
    resultCharts["ch-timeline"] = new Chart($("#ch-timeline"), {
      type: "line",
      data: {
        datasets: Object.keys(tl).map((k) => ({
          label: names[k], data: tl[k].map((p) => ({ x: p.t, y: p.critical })),
          borderColor: css(APPROACH_COLOR[k]), backgroundColor: css(APPROACH_COLOR[k]),
          borderWidth: 2, pointRadius: 0, tension: 0.15,
        })),
      },
      options: {
        maintainAspectRatio: false, animation: { duration: 200 }, interaction: { mode: "nearest", intersect: false, axis: "x" },
        scales: {
          x: axis({ type: "linear", min: -1, max: 8, grid: { display: false }, title: { display: true, text: "Seconds after the earthquake", color: css("--muted") } }),
          y: axis({ beginAtZero: true, title: { display: true, text: "Emergency Mbps", color: css("--muted") } }),
        },
      },
    });
  }

  // ---------------------------------------------------------------- toast
  let toastTimer = null;
  function toast(text, action, fn) {
    $("#toast-text").textContent = text;
    $("#toast-btn").textContent = action;
    $("#toast-btn").onclick = () => { $("#toast").hidden = true; fn(); };
    $("#toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => ($("#toast").hidden = true), 8000);
  }

  // ---------------------------------------------------------------- boot
  api("/api/meta").then((m) => {
    meta = m;
    $("#scenario").innerHTML = m.scenarios.map((s) => `<option value="${s.key}" title="${s.summary}">${s.label}</option>`).join("");
  });
  buildSwitchSeg();
  if (location.hash.length > 1) showTab(location.hash.slice(1));
  connect();
  pollBench.shown = true; // no toast for a result that was already there
  pollBench();
})();
