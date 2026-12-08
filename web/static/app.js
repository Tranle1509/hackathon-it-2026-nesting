"use strict";

// Validated categorical palette (8 slots, fixed order). The 8 largest piece types get a slot;
// smaller types share the neutral "other" fill, and the tooltip always names the exact piece.
const PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const OTHER = "#c9c1b2";
const ENGINE_LABEL = { fast: "Nhanh (solver nền)", strong: "Mạnh (sparrow)", upload: "Tệp tải lên" };
const ENGINE_SHORT = { fast: "Nhanh", strong: "Mạnh", upload: "Tệp tải lên" };
<<<<<<< HEAD
const MODE_RUNTIME = { fast: 30, strong: 120 };
=======
const DEFAULT_TIME = { fast: 20, strong: 110 };
>>>>>>> origin/main
const PAD = { left: 290, right: 140, top: 50, bottom: 170 };   // mm around the sheet, for axis labels

const state = {
  info: null,
  inputName: null, input: null, summary: null, colors: {},
  runs: [], current: -1,
  selectedSet: null,
  view: null, fit: null,
};

const $ = (id) => document.getElementById(id);
const fmtInt = (n) => Math.round(n).toLocaleString("vi-VN");
const fmtNum = (n, d) => n.toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d });
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, body) {
  const opts = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  let j = null;
  try { j = await r.json(); } catch { /* non-JSON */ }
  if (!r.ok) throw new Error((j && j.error) || `Lỗi máy chủ (${r.status})`);
  return j;
}

/* ------------------------------------------------------------------ input */

function showInputError(msg) {
  const el = $("inputError");
  el.textContent = msg || "";
  el.hidden = !msg;
}

async function setInput(input, name) {
  showInputError("");
<<<<<<< HEAD
  if (live.active) { stopLive(); $("progress").hidden = true; $("solveBtn").disabled = false; }
=======
>>>>>>> origin/main
  let summary;
  try {
    summary = (await api("/api/inspect", { input })).summary;
  } catch (e) {
    showInputError(e.message);
    return false;
  }
  state.input = input;
  state.inputName = name;
  state.summary = summary;
  state.colors = colorMap(summary);
  state.selectedSet = null;
  renderFacts();
  renderLegend();
  const sel = $("sampleSelect");
  if ([...sel.options].some((o) => o.value === name)) sel.value = name; else sel.value = "";
  // show the latest run for this input if there is one, otherwise an empty sheet
  const idx = state.runs.map((r) => r.inputName).lastIndexOf(name);
  if (idx >= 0) showRun(idx); else { state.current = -1; renderKpis(null); drawFabric(null); renderRuns(); }
  return true;
}

function colorMap(summary) {
  const order = [...summary.types].sort((a, b) => b.area - a.area);
  const map = {};
  order.forEach((t, i) => { map[t.id] = i < PALETTE.length ? PALETTE[i] : OTHER; });
  return map;
}

async function loadSample(name) {
  try {
    const data = await api(`/api/sample?name=${encodeURIComponent(name)}`);
    await setInput(data.input, name);
  } catch (e) { showInputError(e.message); }
}

function renderFacts() {
  const s = state.summary;
  const facts = [
    ["Tấm vải", `${fmtInt(s.L)} × ${fmtInt(s.W)} mm`],
    ["Loại mảnh / bộ", `${s.types.length} loại, ${s.pieces_per_set} mảnh`],
    ["Diện tích 1 bộ", `${fmtInt(s.set_area)} mm²`],
    ["Trần theo diện tích", `${s.max_sets} bộ`],
  ];
  $("facts").innerHTML = facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
}

function shapePath(t) {
  if (t.radius) return null;
  return t.vertices;
}

function renderLegend() {
  const s = state.summary;
  const items = [...s.types].sort((a, b) => b.area - a.area);
  $("legend").innerHTML = items.map((t) => {
    const color = state.colors[t.id];
    let shape;
    if (t.radius) {
      shape = `<svg viewBox="-1.1 -1.1 2.2 2.2" aria-hidden="true"><circle r="1" fill="${color}" stroke="rgba(25,25,25,.55)" stroke-width="0.04"/></svg>`;
    } else {
      const xs = t.vertices.map((p) => p[0]), ys = t.vertices.map((p) => p[1]);
      const minx = Math.min(...xs), maxx = Math.max(...xs), miny = Math.min(...ys), maxy = Math.max(...ys);
      const w = maxx - minx || 1, h = maxy - miny || 1, m = Math.max(w, h) * 0.06;
      const pts = t.vertices.map(([x, y]) => `${(x - minx).toFixed(2)},${(maxy - y).toFixed(2)}`).join(" ");
      shape = `<svg viewBox="${-m} ${-m} ${w + 2 * m} ${h + 2 * m}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
        <polygon points="${pts}" fill="${color}" stroke="rgba(25,25,25,.55)" stroke-width="${Math.max(w, h) / 90}" stroke-linejoin="round"/></svg>`;
    }
    return `<div class="legend-item" title="${esc(t.id)}: ${fmtInt(t.area)} mm²">${shape}
      <div class="lg-name"><span class="swatch" style="background:${color}"></span><span>${esc(t.id)}</span></div>
      <div class="lg-qty">× ${t.quantity}</div></div>`;
  }).join("");
}

/* ------------------------------------------------------------------ fabric drawing */

function fitView() {
  const s = state.summary || { L: 6000, W: 1500 };
<<<<<<< HEAD
  const right = (live.active && live.stagingMaxX > s.L) ? (live.stagingMaxX - s.L + 110) : PAD.right;
  return { x: -PAD.left, y: -(s.W + PAD.top), w: s.L + PAD.left + right, h: s.W + PAD.top + PAD.bottom };
=======
  return { x: -PAD.left, y: -(s.W + PAD.top), w: s.L + PAD.left + PAD.right, h: s.W + PAD.top + PAD.bottom };
>>>>>>> origin/main
}

function applyView() {
  const v = state.view;
  const svg = $("fabric");
  svg.setAttribute("viewBox", `${v.x} ${v.y} ${v.w} ${v.h}`);
  // keep axis labels ~11px on screen whatever the zoom
  const px = svg.clientWidth || 1000;
  const unitsPerPx = Math.max(v.w / px, v.h / (svg.clientHeight || 300));
  svg.querySelectorAll(".axis-label").forEach((t) => t.setAttribute("font-size", (11.5 * unitsPerPx).toFixed(2)));
}

function niceStep(len) {
  return len > 3000 ? 500 : len > 1200 ? 250 : 100;
}

<<<<<<< HEAD
function buildStaging(L, W, types) {
  const sorted = [...types].sort((a, b) => b.area - a.area);
  const trayX = L + 90;
  let colX = trayX + 35, yTop = W - 40, colW = 0;
  const padY = 35, gapX = 55;
  const slots = {};
  let piecesSvg = "";
  for (const t of sorted) {
    const color = state.colors[t.id] || OTHER;
    let minx, maxx, miny, maxy, rawCx, rawCy;
    if (t.radius) {
      minx = -t.radius; maxx = t.radius; miny = -t.radius; maxy = t.radius;
      rawCx = 0; rawCy = 0;
    } else {
      const xs = t.vertices.map((v) => v[0]), ys = t.vertices.map((v) => v[1]);
      minx = Math.min(...xs); maxx = Math.max(...xs); miny = Math.min(...ys); maxy = Math.max(...ys);
      rawCx = xs.reduce((a, b) => a + b, 0) / xs.length;
      rawCy = ys.reduce((a, b) => a + b, 0) / ys.length;
    }
    const w = maxx - minx, h = maxy - miny;
    if (yTop - h < 40 && yTop < W - 40) {
      colX += colW + gapX;
      yTop = W - 40;
      colW = 0;
    }
    const dx = colX - minx, dy = (yTop - h) - miny;
    slots[t.id] = { cx: rawCx + dx, cy: rawCy + dy, rot: 0 };
    if (t.radius) {
      piecesSvg += `<circle class="staging-piece" cx="${dx.toFixed(2)}" cy="${dy.toFixed(2)}" r="${t.radius}" fill="${color}" stroke-width="0.6" vector-effect="non-scaling-stroke"/>`;
    } else {
      const pts = t.vertices.map(([x, y]) => `${(x + dx).toFixed(2)},${(y + dy).toFixed(2)}`).join(" ");
      piecesSvg += `<polygon class="staging-piece" points="${pts}" fill="${color}" stroke-width="0.6" vector-effect="non-scaling-stroke"/>`;
    }
    colW = Math.max(colW, w);
    yTop -= h + padY;
  }
  const maxX = colX + colW + 45;
  const trayW = maxX - trayX;
  const traySvg = `<rect class="staging-sheet" x="${trayX}" y="0" width="${trayW}" height="${W}" stroke-width="1" vector-effect="non-scaling-stroke"/>
    <g id="staging">${piecesSvg}</g>`;
  const labelSvg = `<text class="axis-label" x="${trayX + trayW / 2}" y="55" text-anchor="middle">KHU VỰC CHỜ</text>`;
  return { traySvg, labelSvg, slots, maxX };
}

function drawFabric(run) {
  const s = state.summary || { L: 6000, W: 1500 };
  const L = s.L, W = s.W;
  let staging = null;
  if (live.active && state.summary) {
    staging = buildStaging(L, W, state.summary.types);
    live.stagingSlots = staging.slots;
    live.stagingMaxX = staging.maxX;
  } else {
    live.stagingSlots = {};
    live.stagingMaxX = 0;
  }
  state.fit = fitView();
  if (!state.view || state.view.__forInput !== state.inputName || live.resetView) {
    state.view = { ...state.fit, __forInput: state.inputName };
    live.resetView = false;
=======
function drawFabric(run) {
  const s = state.summary || { L: 6000, W: 1500 };
  const L = s.L, W = s.W;
  state.fit = fitView();
  if (!state.view || state.view.__forInput !== state.inputName) {
    state.view = { ...state.fit, __forInput: state.inputName };
>>>>>>> origin/main
  }
  const step = niceStep(L);
  let grid = "";
  for (let x = step; x < L; x += step) grid += `<line class="grid-line" x1="${x}" y1="0" x2="${x}" y2="${W}" vector-effect="non-scaling-stroke"/>`;
  for (let y = step; y < W; y += step) grid += `<line class="grid-line" x1="0" y1="${y}" x2="${L}" y2="${y}" vector-effect="non-scaling-stroke"/>`;
  let labels = "";
  for (let x = 0; x <= L; x += step) labels += `<text class="axis-label" x="${x}" y="${55}" text-anchor="middle">${fmtInt(x)}</text>`;
  for (let y = 0; y <= W; y += step) labels += `<text class="axis-label" x="${-18}" y="${-y + 14}" text-anchor="end">${fmtInt(y)}</text>`;
  labels += `<text class="axis-label" x="${L}" y="${125}" text-anchor="end">mm</text>`;
<<<<<<< HEAD
  if (staging) labels += staging.labelSvg;
=======
>>>>>>> origin/main

  let pieces = "";
  if (run) {
    const types = Object.fromEntries(state.summary.types.map((t) => [t.id, t]));
    run.solution.placements.forEach((p, i) => {
      const color = state.colors[p.piece_id] || OTHER;
      if (p.center) {
        const r = types[p.piece_id] ? types[p.piece_id].radius : 0;
        pieces += `<circle class="piece" data-i="${i}" data-s="${p.set_id}" cx="${p.center[0]}" cy="${p.center[1]}" r="${r}" fill="${color}" stroke-width="0.6" vector-effect="non-scaling-stroke"/>`;
      } else {
        const pts = p.vertices.map((v) => `${v[0].toFixed(3)},${v[1].toFixed(3)}`).join(" ");
        pieces += `<polygon class="piece" data-i="${i}" data-s="${p.set_id}" points="${pts}" fill="${color}" stroke-width="0.6" vector-effect="non-scaling-stroke"/>`;
      }
    });
  }
  $("fabric").innerHTML = `
    <g transform="scale(1,-1)">
      <rect class="fabric-sheet" x="0" y="0" width="${L}" height="${W}" stroke-width="1.2" vector-effect="non-scaling-stroke"/>
      ${grid}
<<<<<<< HEAD
      ${staging ? staging.traySvg : ""}
=======
>>>>>>> origin/main
      <g id="pieces">${pieces}</g>
    </g>
    <g>${labels}</g>`;
  applyView();
  applySelection();
  $("viewerTitle").textContent = run
    ? `${run.inputName} · ${ENGINE_LABEL[run.engine]} · ${run.stats.n} bộ, ${run.stats.pieces} mảnh`
    : `Tấm vải ${fmtInt(L)} × ${fmtInt(W)} mm`;
  const errs = run ? run.stats.errors : [];
  $("errors").innerHTML = errs.map((e) => `<li>${esc(e)}</li>`).join("");
  $("errors").hidden = !errs.length;
}

function applySelection() {
  const g = $("pieces");
  if (!g) return;
  g.classList.toggle("dim", state.selectedSet !== null);
  g.querySelectorAll(".piece").forEach((el) => el.classList.toggle("sel", Number(el.dataset.s) === state.selectedSet));
<<<<<<< HEAD
  if (live.active) {
    if (state.selectedSet !== null) {
      const k = g.querySelectorAll(`.piece[data-s="${state.selectedSet}"]`).length;
      $("viewerTitle").textContent = `Đang chọn bộ ${state.selectedSet} (${k} mảnh) · bấm nền để bỏ chọn`;
    } else {
      updateLiveTitle();
    }
    return;
  }
=======
>>>>>>> origin/main
  const run = state.runs[state.current];
  if (run && state.selectedSet !== null) {
    const k = run.solution.placements.filter((p) => p.set_id === state.selectedSet).length;
    $("viewerTitle").textContent = `Đang chọn bộ ${state.selectedSet} (${k} mảnh) · bấm nền để bỏ chọn`;
  } else if (run) {
    $("viewerTitle").textContent = `${run.inputName} · ${ENGINE_LABEL[run.engine]} · ${run.stats.n} bộ, ${run.stats.pieces} mảnh`;
  }
}

/* ------------------------------------------------------------------ zoom, pan, tooltip */

function zoomAt(factor, cx, cy) {
  const v = state.view, f = state.fit;
  let w = Math.min(f.w, Math.max(120, v.w * factor));
  const k = w / v.w;
  const h = v.h * k;
  let x = cx - (cx - v.x) * k, y = cy - (cy - v.y) * k;
  // keep the sheet in view
  x = Math.min(f.x + f.w - w * 0.2, Math.max(f.x - w * 0.8, x));
  y = Math.min(f.y + f.h - h * 0.2, Math.max(f.y - h * 0.8, y));
  state.view = { x, y, w, h, __forInput: state.inputName };
  applyView();
}

function svgPoint(evt) {
  const svg = $("fabric");
  const pt = svg.createSVGPoint();
  pt.x = evt.clientX; pt.y = evt.clientY;
  return pt.matrixTransform(svg.getScreenCTM().inverse());
}

function setupViewer() {
  const viewer = $("viewer");
  const svg = $("fabric");
  viewer.addEventListener("wheel", (e) => {
    e.preventDefault();
    const p = svgPoint(e);
    zoomAt(e.deltaY > 0 ? 1.18 : 1 / 1.18, p.x, p.y);
  }, { passive: false });

  let drag = null;
  viewer.addEventListener("pointerdown", (e) => {
<<<<<<< HEAD
    if (e.button !== 0) return;
=======
    if (e.button !== 0 || !$("progress").hidden) return;
>>>>>>> origin/main
    drag = { x: e.clientX, y: e.clientY, v: { ...state.view }, moved: false, target: e.target };
    viewer.setPointerCapture(e.pointerId);
  });
  viewer.addEventListener("pointermove", (e) => {
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) > 4) { drag.moved = true; viewer.classList.add("dragging"); hideTooltip(); }
      if (drag.moved) {
        const scale = drag.v.w / svg.clientWidth;
        state.view = { ...drag.v, x: drag.v.x - dx * scale, y: drag.v.y - dy * scale, __forInput: state.inputName };
        applyView();
      }
      return;
    }
    const el = e.target.closest && e.target.closest(".piece");
    if (el) showTooltip(el, e); else hideTooltip();
  });
  viewer.addEventListener("pointerup", (e) => {
    if (!drag) return;
    const wasClick = !drag.moved;
    const target = drag.target;
    drag = null;
    viewer.classList.remove("dragging");
    if (wasClick) {
      const el = target.closest && target.closest(".piece");
      state.selectedSet = el ? Number(el.dataset.s) : null;
      applySelection();
    }
  });
  viewer.addEventListener("pointerleave", hideTooltip);
  $("zoomIn").addEventListener("click", () => { const v = state.view; zoomAt(1 / 1.4, v.x + v.w / 2, v.y + v.h / 2); });
  $("zoomOut").addEventListener("click", () => { const v = state.view; zoomAt(1.4, v.x + v.w / 2, v.y + v.h / 2); });
  $("zoomFit").addEventListener("click", () => { state.view = { ...state.fit, __forInput: state.inputName }; applyView(); });
  window.addEventListener("resize", () => state.view && applyView());
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { state.selectedSet = null; applySelection(); } });
}

function rotationDeg(p) {
  const t = state.summary.types.find((x) => x.id === p.piece_id);
  if (!t || !t.vertices || !p.vertices) return null;
  const [a, b] = t.vertices, [c, d] = p.vertices;
  let deg = (Math.atan2(d[1] - c[1], d[0] - c[0]) - Math.atan2(b[1] - a[1], b[0] - a[0])) * 180 / Math.PI;
  deg = ((deg % 360) + 360) % 360;
  return deg >= 359.995 ? 0 : deg;
}

function showTooltip(el, e) {
  const run = state.runs[state.current];
<<<<<<< HEAD
  const p = live.active ? live.byEl.get(el) : (run ? run.solution.placements[Number(el.dataset.i)] : null);
  if (!p) return;
=======
  if (!run) return;
  const p = run.solution.placements[Number(el.dataset.i)];
>>>>>>> origin/main
  const t = state.summary.types.find((x) => x.id === p.piece_id);
  const rot = rotationDeg(p);
  const tip = $("tooltip");
  tip.innerHTML = `<div class="tt-row"><span class="swatch" style="background:${state.colors[p.piece_id] || OTHER}"></span><b>${esc(p.piece_id)}</b> · bộ ${p.set_id}</div>
    <div>Diện tích ${t ? fmtInt(t.area) : "?"} mm²${rot === null ? "" : ` · xoay ${fmtNum(rot, 1)}°`}</div>`;
  tip.hidden = false;
  const box = $("viewer").getBoundingClientRect();
  let x = e.clientX - box.left + 14, y = e.clientY - box.top + 14;
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  if (x + tw > box.width - 6) x = e.clientX - box.left - tw - 14;
  if (y + th > box.height - 6) y = e.clientY - box.top - th - 14;
  tip.style.left = `${x}px`; tip.style.top = `${y}px`;
}

function hideTooltip() { $("tooltip").hidden = true; }

/* ------------------------------------------------------------------ KPIs and runs */

function renderKpis(run) {
  const s = state.summary;
  if (!run) {
    $("kpiSets").textContent = "–";
    $("kpiSetsSub").textContent = s ? `trần theo diện tích: ${s.max_sets} bộ` : " ";
    ["kpiUtil", "kpiWaste", "kpiTime"].forEach((id) => { $(id).textContent = "–"; });
    $("kpiUtilSub").textContent = " "; $("kpiWasteSub").textContent = " "; $("kpiTimeSub").textContent = " ";
    $("kpiStatus").textContent = "–"; $("kpiStatusSub").textContent = " ";
    $("dlOfficial").disabled = true; $("dlSite").disabled = true;
    return;
  }
  const st = run.stats;
  $("kpiSets").textContent = `${st.n}`;
  $("kpiSetsSub").textContent = `trần theo diện tích: ${Math.floor(st.area_bound + 1e-9)} bộ`;
  $("kpiUtil").textContent = `${fmtNum(st.utilization * 100, 1)}%`;
  $("kpiUtilSub").textContent = `${fmtInt(st.fabric_area - st.waste_area)} / ${fmtInt(st.fabric_area)} mm²`;
  $("kpiWaste").textContent = `${fmtInt(st.waste_area)}`;
  $("kpiWasteSub").textContent = `mm² · ${fmtNum(st.waste_area / st.fabric_area * 100, 1)}% tấm vải`;
  if (st.seconds === null || st.seconds === undefined) {
    $("kpiTime").textContent = "–"; $("kpiTimeSub").textContent = ENGINE_SHORT[run.engine];
  } else {
    $("kpiTime").textContent = `${fmtNum(st.seconds, 1)} giây`;
    $("kpiTimeSub").textContent = `${ENGINE_SHORT[run.engine]}${st.seconds > 120 ? " · vượt 2 phút!" : " · dưới 2 phút"}`;
  }
  $("kpiStatus").innerHTML = st.valid
    ? `<span class="status-icon good" aria-hidden="true">✓</span><span>Hợp lệ</span>`
    : `<span class="status-icon bad" aria-hidden="true">✕</span><span>Không hợp lệ</span>`;
  $("kpiStatusSub").textContent = st.valid ? "khe ≥ 1 mm, đủ bộ" : `${st.errors.length} lỗi · tính 0 bộ`;
  $("dlOfficial").disabled = false;
  $("dlSite").disabled = !st.pieces;
}

function renderRuns() {
  const body = $("runsBody");
  if (!state.runs.length) {
    body.innerHTML = `<tr class="empty"><td colspan="8">Chưa có lần chạy nào. Chọn bộ rập rồi bấm “Xếp vải”.</td></tr>`;
    return;
  }
  body.innerHTML = state.runs.map((r, i) => {
    const st = r.stats;
    return `<tr data-i="${i}" class="${i === state.current ? "current" : ""}" tabindex="0" aria-label="Xem lần chạy ${i + 1}">
      <td>${i + 1}</td><td>${esc(r.inputName)}</td><td>${ENGINE_LABEL[r.engine]}</td>
      <td class="num"><b>${st.n}</b> / ${Math.floor(st.area_bound + 1e-9)}</td>
      <td class="num">${fmtNum(st.utilization * 100, 1)}%</td>
      <td class="num">${fmtInt(st.waste_area)}</td>
      <td class="num">${st.seconds == null ? "–" : `${fmtNum(st.seconds, 1)} s`}</td>
      <td><span class="tag"><span class="dot ${st.valid ? "ok" : "off"}"></span>${st.valid ? "Hợp lệ" : "Lỗi"}</span></td></tr>`;
  }).reverse().join("");
}

function showRun(i) {
<<<<<<< HEAD
  if (live.active) { stopLive(); $("progress").hidden = true; $("solveBtn").disabled = false; }
=======
>>>>>>> origin/main
  const run = state.runs[i];
  state.current = i;
  state.selectedSet = null;
  if (run.inputName !== state.inputName) {
    state.input = run.input; state.inputName = run.inputName; state.summary = run.summary; state.colors = run.colors;
    renderFacts(); renderLegend();
    const sel = $("sampleSelect");
    sel.value = [...sel.options].some((o) => o.value === run.inputName) ? run.inputName : "";
  }
  renderKpis(run);
  drawFabric(run);
  renderRuns();
}

function addRun(engine, solution, stats) {
  state.runs.push({ engine, solution, stats, input: state.input, inputName: state.inputName, summary: state.summary, colors: state.colors });
  showRun(state.runs.length - 1);
}

<<<<<<< HEAD
/* ------------------------------------------------------------------ solving (real-time SSE) */

const SVG_NS = "http://www.w3.org/2000/svg";

const live = {
  active: false,
  finishing: false,
  engine: "fast",
  es: null,
  nodes: new Map(),      // key -> { el, cx, cy, rot, p, anim }
  byEl: new WeakMap(),   // SVGElement -> placement
  occ: new Map(),        // "set_id:piece_id" -> count
  queue: [],             // [{ key, p, pose, trials }]
  anims: new Set(),      // nodes with active animations
  raf: 0,
  lastRelease: 0,
  placedCount: 0,
  nSets: 0,
  types: {},
  stagingSlots: {},
  stagingMaxX: 0,
  resetView: false,
};

function wrapDeg(d) {
  return ((d % 360) + 540) % 360 - 180;
}

function easeInOut(u) {
  return u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
}

function piecePose(p) {
  if (p.center) return { cx: p.center[0], cy: p.center[1], rot: 0 };
  const n = p.vertices.length;
  let sx = 0, sy = 0;
  for (const [x, y] of p.vertices) { sx += x; sy += y; }
  return { cx: sx / n, cy: sy / n, rot: rotationDeg(p) || 0 };
}

function applyAnimTransform(el, tx, ty, ang, cx, cy) {
  el.setAttribute("transform", `translate(${tx.toFixed(2)},${ty.toFixed(2)}) rotate(${ang.toFixed(2)} ${cx.toFixed(2)} ${cy.toFixed(2)})`);
}

function evalWaypoints(anim, now) {
  let t = now - anim.startMs;
  const segs = anim.segs;
  for (let i = 0; i < segs.length; i++) {
    const s = segs[i];
    const total = s.durMs + (s.holdMs || 0);
    if (t < total || i === segs.length - 1 && t <= total) {
      const u = s.durMs > 0 ? Math.min(1, t / s.durMs) : 1;
      const e = easeInOut(u);
      return {
        cx: s.ax + (s.bx - s.ax) * e,
        cy: s.ay + (s.by - s.ay) * e,
        rot: s.ar + wrapDeg(s.br - s.ar) * e,
        valid: s.valid,
        atTarget: u > 0.65,
        done: false,
      };
    }
    t -= total;
  }
  const last = segs[segs.length - 1];
  return { cx: last.bx, cy: last.by, rot: last.br, valid: true, atTarget: true, done: true };
}

function visualPose(node, now) {
  if (!node.anim) return { cx: node.cx, cy: node.cy, rot: node.rot };
  const st = evalWaypoints(node.anim, now);
  return { cx: st.cx, cy: st.cy, rot: st.rot };
}

function curateTrials(trials, finalPose, maxTrials) {
  if (!trials || !trials.length || maxTrials <= 0) return [];
  const uniq = [];
  for (const t of trials) {
    const prev = uniq[uniq.length - 1];
    if (prev && Math.hypot(t.cx - prev.cx, t.cy - prev.cy) < 2 && Math.abs(wrapDeg(t.rot - prev.rot)) < 1 && t.valid === prev.valid) {
      continue;
    }
    uniq.push(t);
  }
  // Drop trailing copy if identical to final accepted pose
  while (uniq.length) {
    const last = uniq[uniq.length - 1];
    if (last.valid && Math.hypot(last.cx - finalPose.cx, last.cy - finalPose.cy) < 1 && Math.abs(wrapDeg(last.rot - finalPose.rot)) < 1) {
      uniq.pop();
    } else {
      break;
    }
  }
  if (uniq.length <= maxTrials) return uniq;
  const picked = [uniq[0]];
  const bad = uniq.find((t, i) => i > 0 && !t.valid);
  if (bad && picked.length < maxTrials) picked.push(bad);
  const diffAng = uniq.find((t) => !picked.includes(t) && Math.abs(wrapDeg(t.rot - picked[0].rot)) > 5);
  if (diffAng && picked.length < maxTrials) picked.push(diffAng);
  const lastAlt = uniq[uniq.length - 1];
  if (!picked.includes(lastAlt) && picked.length < maxTrials) picked.push(lastAlt);
  return picked.slice(0, maxTrials);
}

function makeSegs(points) {
  const segs = [];
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i], b = points[i + 1];
    segs.push({
      ax: a.cx, ay: a.cy, ar: a.rot,
      bx: b.cx, by: b.cy, br: b.rot,
      valid: b.valid !== false,
      durMs: b.durMs,
      holdMs: b.holdMs || 0,
    });
  }
  return segs;
}

function buildPieceAnim(startSlot, trials, finalPose, idx, qLen, finishing, now) {
  let maxTrials = 4, entryMs = 175, trialMs = 125, holdBadMs = 65, settleMs = 120;
  if (finishing && qLen > 30) {
    maxTrials = qLen > 120 ? 0 : 1;
    entryMs = qLen > 120 ? 32 : 48;
    trialMs = 32;
    holdBadMs = 0;
    settleMs = 35;
  } else if (idx >= 45 || qLen >= 80) {
    maxTrials = 1;
    entryMs = 85;
    trialMs = 60;
    holdBadMs = 20;
    settleMs = 65;
  } else if (idx >= 14) {
    maxTrials = 2;
    entryMs = 120;
    trialMs = 88;
    holdBadMs = 35;
    settleMs = 85;
  }
  const chosen = curateTrials(trials, finalPose, maxTrials);
  const pts = [{ cx: startSlot.cx, cy: startSlot.cy, rot: startSlot.rot, valid: true }];
  chosen.forEach((t, i) => {
    pts.push({
      cx: t.cx,
      cy: t.cy,
      rot: t.rot,
      valid: t.valid,
      durMs: i === 0 ? entryMs : trialMs,
      holdMs: t.valid === false ? holdBadMs : 15,
    });
  });
  pts.push({
    cx: finalPose.cx,
    cy: finalPose.cy,
    rot: finalPose.rot,
    valid: true,
    durMs: chosen.length === 0 ? entryMs : settleMs,
    holdMs: 0,
  });
  return { startMs: now, segs: makeSegs(pts), isTrial: true };
}

function createPieceElement(p) {
  const color = state.colors[p.piece_id] || OTHER;
  let el;
  if (p.center) {
    el = document.createElementNS(SVG_NS, "circle");
    const r = live.types[p.piece_id] ? live.types[p.piece_id].radius : 0;
    el.setAttribute("cx", String(p.center[0]));
    el.setAttribute("cy", String(p.center[1]));
    el.setAttribute("r", String(r));
  } else {
    el = document.createElementNS(SVG_NS, "polygon");
    el.setAttribute("points", p.vertices.map((v) => `${v[0].toFixed(3)},${v[1].toFixed(3)}`).join(" "));
  }
  el.setAttribute("class", "piece");
  el.setAttribute("data-s", String(p.set_id));
  el.setAttribute("fill", color);
  el.setAttribute("stroke-width", "0.6");
  el.setAttribute("vector-effect", "non-scaling-stroke");
  if (state.selectedSet !== null && p.set_id === state.selectedSet) el.classList.add("sel");
  live.byEl.set(el, p);
  return el;
}

function updatePieceGeometry(el, p) {
  if (p.center) {
    el.setAttribute("cx", String(p.center[0]));
    el.setAttribute("cy", String(p.center[1]));
  } else {
    el.setAttribute("points", p.vertices.map((v) => `${v[0].toFixed(3)},${v[1].toFixed(3)}`).join(" "));
  }
  el.setAttribute("data-s", String(p.set_id));
  live.byEl.set(el, p);
}

function updateLiveTitle() {
  if (!live.active || state.selectedSet !== null) return;
  const count = live.nodes.size;
  const setsTxt = live.nSets > 0 ? `${live.nSets} bộ, ` : "";
  $("viewerTitle").textContent = `${state.inputName} · ${ENGINE_LABEL[live.engine]} · đang xếp (${setsTxt}${count} mảnh)`;
}

function updateLiveKpis(data) {
  const s = state.summary;
  $("kpiSets").textContent = `${data.n}`;
  $("kpiSetsSub").textContent = s ? `trần theo diện tích: ${s.max_sets} bộ` : " ";
  $("kpiUtil").textContent = `${fmtNum(data.utilization * 100, 1)}%`;
  $("kpiUtilSub").textContent = `${fmtInt(data.fabric_area - data.waste_area)} / ${fmtInt(data.fabric_area)} mm²`;
  $("kpiWaste").textContent = `${fmtInt(data.waste_area)}`;
  $("kpiWasteSub").textContent = `mm² · ${fmtNum(data.waste_area / data.fabric_area * 100, 1)}% tấm vải`;
  $("kpiStatus").textContent = "Đang tối ưu…";
  $("kpiStatusSub").textContent = `${data.pieces} mảnh đã nhận`;
}

function ensureLiveTick() {
  if (!live.raf) live.raf = requestAnimationFrame(tickLive);
}

function tickLive(now) {
  live.raf = 0;
  const g = $("pieces");

  // Update all active animations first so sequential release checks exact completion
  for (const node of live.anims) {
    const st = evalWaypoints(node.anim, now);
    if (st.done) {
      node.el.removeAttribute("transform");
      node.el.classList.remove("trying", "trying-bad");
      node.el.classList.add("settled");
      node.anim = null;
      live.anims.delete(node);
    } else {
      applyAnimTransform(node.el, st.cx - node.cx, st.cy - node.cy, wrapDeg(st.rot - node.rot), node.cx, node.cy);
      if (node.anim.isTrial) {
        const bad = !st.valid && st.atTarget;
        node.el.classList.toggle("trying-bad", bad);
        node.el.classList.toggle("trying", !bad);
      }
    }
  }

  if (g && live.queue.length > 0) {
    let activeTrials = 0;
    for (const node of live.anims) if (node.anim && node.anim.isTrial) activeTrials++;

    const qLen = live.queue.length;
    const sequential = !live.finishing && live.placedCount < 45 && qLen < 80;
    const maxInFlight = sequential ? 1 : (live.finishing && qLen > 40 ? 5 : 3);
    const interval = sequential ? 0 : (live.finishing && qLen > 40 ? Math.max(8, 900 / qLen) : 34);

    while (live.queue.length > 0 && activeTrials < maxInFlight && (sequential || !live.lastRelease || now - live.lastRelease >= interval)) {
      const item = live.queue.shift();
      if (live.nodes.has(item.key)) continue;
      const el = createPieceElement(item.p);
      const startSlot = live.stagingSlots[item.p.piece_id] || { cx: (state.summary ? state.summary.L : 6000) + 200, cy: (state.summary ? state.summary.W : 1500) / 2, rot: 0 };
      const anim = buildPieceAnim(startSlot, item.trials, item.pose, live.placedCount, qLen, live.finishing, now);
      const node = {
        el,
        cx: item.pose.cx,
        cy: item.pose.cy,
        rot: item.pose.rot,
        p: item.p,
        anim,
      };
      const st0 = evalWaypoints(anim, now);
      applyAnimTransform(el, st0.cx - node.cx, st0.cy - node.cy, wrapDeg(st0.rot - node.rot), node.cx, node.cy);
      el.classList.add("trying");
      g.appendChild(el);
      live.nodes.set(item.key, node);
      live.anims.add(node);
      live.placedCount++;
      activeTrials++;
      live.lastRelease = now;
      updateLiveTitle();
      if (sequential) break;
    }
  }

  if (live.active || live.queue.length > 0 || live.anims.size > 0) {
    live.raf = requestAnimationFrame(tickLive);
  }
}

function enqueuePlace(p, trials) {
  const baseKey = `${p.set_id}:${p.piece_id}`;
  const occ = live.occ.get(baseKey) || 0;
  live.occ.set(baseKey, occ + 1);
  const key = `${baseKey}:${occ}`;
  live.queue.push({ key, p, pose: piecePose(p), trials: trials || [] });
  ensureLiveTick();
}

function reconcileSolution(sol) {
  const placements = (sol && sol.placements) || [];
  const nextOcc = new Map();
  const nextMap = new Map();
  for (const p of placements) {
    const baseKey = `${p.set_id}:${p.piece_id}`;
    const occ = nextOcc.get(baseKey) || 0;
    nextOcc.set(baseKey, occ + 1);
    nextMap.set(`${baseKey}:${occ}`, { p, pose: piecePose(p) });
  }
  live.occ = nextOcc;

  for (const [key, node] of live.nodes) {
    if (!nextMap.has(key)) {
      node.el.remove();
      live.nodes.delete(key);
      live.anims.delete(node);
    }
  }

  const nextQueue = [];
  const queuedKeys = new Set();
  for (const item of live.queue) {
    const upd = nextMap.get(item.key);
    if (upd) {
      item.p = upd.p;
      item.pose = upd.pose;
      nextQueue.push(item);
      queuedKeys.add(item.key);
    }
  }
  live.queue = nextQueue;

  const now = performance.now();
  for (const [key, { p, pose }] of nextMap) {
    const node = live.nodes.get(key);
    if (node) {
      const moved = Math.hypot(pose.cx - node.cx, pose.cy - node.cy) > 0.05 ||
        Math.abs(wrapDeg(pose.rot - node.rot)) > 0.05;
      if (moved) {
        const cur = visualPose(node, now);
        updatePieceGeometry(node.el, p);
        node.p = p;
        node.cx = pose.cx;
        node.cy = pose.cy;
        node.rot = pose.rot;
        node.el.classList.remove("trying-bad");
        node.el.classList.add("trying");
        node.anim = {
          startMs: now,
          isTrial: false,
          segs: makeSegs([
            { cx: cur.cx, cy: cur.cy, rot: cur.rot, valid: true },
            { cx: pose.cx, cy: pose.cy, rot: pose.rot, valid: true, durMs: 360, holdMs: 0 },
          ]),
        };
        applyAnimTransform(node.el, cur.cx - pose.cx, cur.cy - pose.cy, wrapDeg(cur.rot - pose.rot), node.cx, node.cy);
        live.anims.add(node);
      } else {
        node.p = p;
        live.byEl.set(node.el, p);
      }
    } else if (!queuedKeys.has(key)) {
      live.queue.push({ key, p, pose, trials: [] });
    }
  }
  updateLiveTitle();
  ensureLiveTick();
}

function startLive(engine) {
  stopLive();
  live.active = true;
  live.finishing = false;
  live.engine = engine;
  live.nodes.clear();
  live.occ.clear();
  live.queue = [];
  live.anims.clear();
  live.lastRelease = 0;
  live.placedCount = 0;
  live.nSets = 0;
  live.types = Object.fromEntries(state.summary.types.map((t) => [t.id, t]));
  live.resetView = true;
  state.current = -1;
  state.selectedSet = null;
  renderKpis(null);
  drawFabric(null);
  renderRuns();
  updateLiveTitle();
}

function stopLive() {
  const wasActive = live.active;
  live.active = false;
  live.finishing = false;
  if (live.cancel) { const fn = live.cancel; live.cancel = null; fn(); }
  if (live.es) { live.es.close(); live.es = null; }
  if (live.raf) { cancelAnimationFrame(live.raf); live.raf = 0; }
  live.queue = [];
  live.anims.clear();
  live.nodes.clear();
  live.occ.clear();
  if (wasActive) live.resetView = true;
}

function waitLiveSettled(maxWaitMs = 4500) {
  const t0 = performance.now();
  return new Promise((resolve) => {
    function check() {
      if ((live.queue.length === 0 && live.anims.size === 0) || performance.now() - t0 >= maxWaitMs) {
        resolve();
      } else {
        requestAnimationFrame(check);
      }
    }
    check();
  });
}
=======
/* ------------------------------------------------------------------ solving */
>>>>>>> origin/main

function selectedEngine() { return document.querySelector("input[name=engine]:checked").value; }

async function solve() {
  if (!state.input) { showInputError("Hãy chọn hoặc nạp một bộ rập trước."); return; }
  const engine = selectedEngine();
<<<<<<< HEAD
  const time = MODE_RUNTIME[engine];
=======
  const time = Number($("timeRange").value);
>>>>>>> origin/main
  $("solveBtn").disabled = true;
  const prog = $("progress");
  prog.hidden = false;
  $("progressTitle").textContent = `Đang xếp bằng thuật toán ${ENGINE_LABEL[engine]}…`;
  $("progressFill").style.width = "0%";
  $("progressLog").textContent = "";
  $("progressTime").textContent = `0 / ${time} giây`;
  hideTooltip();
<<<<<<< HEAD
  startLive(engine);
  const logs = [];
  let budget = MODE_RUNTIME[engine];

  const updateElapsed = (elapsed) => {
    const el = Math.min(elapsed || 0, budget);
    $("progressFill").style.width = `${Math.min(100, ((elapsed || 0) / budget) * 100)}%`;
    $("progressTime").textContent = `${fmtNum(el, 0)} / ${budget} giây`;
  };

  try {
    const { job_id } = await api("/api/solve", { input: state.input, engine });
    await new Promise((resolve, reject) => {
      const es = new EventSource(`/api/stream?id=${encodeURIComponent(job_id)}`);
      live.es = es;
      let finished = false;
      let cancelled = false;
      live.cancel = () => { cancelled = true; finished = true; resolve(); };

      es.addEventListener("status", (e) => {
        const d = JSON.parse(e.data);
        if (d.budget) budget = d.budget;
        $("progressTitle").textContent = `Đang xếp bằng thuật toán ${ENGINE_LABEL[engine]}…`;
        updateElapsed(d.elapsed);
      });

      es.addEventListener("tick", (e) => {
        const d = JSON.parse(e.data);
        if (d.status === "queued") {
          $("progressTitle").textContent = "Đang chờ lượt chạy trước xong…";
        } else {
          updateElapsed(d.elapsed);
        }
      });

      es.addEventListener("log", (e) => {
        const d = JSON.parse(e.data);
        logs.push(d.line);
        const el = $("progressLog");
        el.textContent = logs.join("\n");
        el.scrollTop = el.scrollHeight;
        updateElapsed(d.elapsed);
      });

      es.addEventListener("place", (e) => {
        const d = JSON.parse(e.data);
        enqueuePlace(d.placement, d.trials);
      });

      es.addEventListener("solution", (e) => {
        const d = JSON.parse(e.data);
        live.nSets = d.n;
        updateLiveKpis(d);
        reconcileSolution(d.solution);
        updateElapsed(d.elapsed);
      });

      es.addEventListener("done", async (e) => {
        finished = true;
        es.close();
        live.es = null;
        const d = JSON.parse(e.data);
        updateElapsed(budget);
        live.finishing = true;
        live.nSets = d.result.stats.n;
        reconcileSolution(d.result.solution);
        await waitLiveSettled(4500);
        if (cancelled) return;
        live.cancel = null;
        stopLive();
        addRun(engine, d.result.solution, d.result.stats);
        resolve();
      });

      es.addEventListener("job_error", (e) => {
        finished = true;
        es.close();
        live.es = null;
        live.cancel = null;
        const d = JSON.parse(e.data);
        reject(new Error(d.error || "Thuật toán gặp lỗi."));
      });

      es.onerror = () => {
        if (finished) return;
        es.close();
        live.es = null;
        live.cancel = null;
        reject(new Error("Mất kết nối luồng trực tiếp với máy chủ."));
      };
    });
    prog.hidden = true;
  } catch (e) {
    stopLive();
    $("progressTitle").textContent = `Lỗi: ${e.message}`;
    $("progressFill").style.width = "0%";
=======
  try {
    const { job_id } = await api("/api/solve", { input: state.input, engine, time });
    for (;;) {
      await new Promise((r) => setTimeout(r, 700));
      const job = await api(`/api/job?id=${job_id}`);
      if (job.status === "queued") { $("progressTitle").textContent = "Đang chờ lượt chạy trước xong…"; continue; }
      const el = Math.min(job.elapsed, job.budget);
      $("progressFill").style.width = `${Math.min(100, (job.elapsed / job.budget) * 100)}%`;
      $("progressTime").textContent = `${fmtNum(el, 0)} / ${job.budget} giây`;
      $("progressLog").textContent = (job.log || []).join("\n");
      if (job.status === "done") { addRun(engine, job.result.solution, job.result.stats); break; }
      if (job.status === "error") throw new Error(job.error || "Thuật toán gặp lỗi.");
    }
    prog.hidden = true;
  } catch (e) {
    $("progressTitle").textContent = `Lỗi: ${e.message}`;
    $("progressFill").style.width = "0%";
    setTimeout(() => { prog.hidden = true; }, 4000);
>>>>>>> origin/main
  } finally {
    $("solveBtn").disabled = false;
  }
}

/* ------------------------------------------------------------------ files */

function readJsonFile(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => { try { resolve(JSON.parse(fr.result)); } catch { reject(new Error(`Tệp ${file.name} không phải JSON hợp lệ.`)); } };
    fr.onerror = () => reject(new Error(`Không đọc được tệp ${file.name}.`));
    fr.readAsText(file);
  });
}

function download(obj, name) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(obj)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
<<<<<<< HEAD
  requestAnimationFrame(() => URL.revokeObjectURL(url));
=======
  setTimeout(() => URL.revokeObjectURL(url), 1000);
>>>>>>> origin/main
}

function baseName() {
  const run = state.runs[state.current];
  return `${(run.inputName || "input").replace(/\.json$/i, "")}_n${run.stats.n}`;
}

/* ------------------------------------------------------------------ init */

async function init() {
  setupViewer();
  state.summary = null;
  drawFabric(null);
  renderKpis(null);

  try {
    state.info = await api("/api/info");
<<<<<<< HEAD
  } catch { state.info = { sparrow: false, time_limit_max: 120 }; }
  const ok = state.info.sparrow;
  $("engineStatus").innerHTML = `<span class="dot ${ok ? "ok" : "off"}"></span>Thuật toán mạnh: ${ok ? "sẵn sàng" : "chưa build sparrow"}`;
  if (!ok) {
    $("strongEngine").title = "Sparrow chưa build; STRONG MODE sẽ dùng fallback 8 góc";
  }
=======
  } catch { state.info = { sparrow: false, time_limit_max: 115 }; }
  const ok = state.info.sparrow;
  $("engineStatus").innerHTML = `<span class="dot ${ok ? "ok" : "off"}"></span>Thuật toán mạnh: ${ok ? "sẵn sàng" : "chưa build sparrow"}`;
  if (!ok) {
    const lab = $("strongEngine");
    lab.classList.add("disabled");
    lab.querySelector("input").disabled = true;
  }
  $("timeRange").max = state.info.time_limit_max;

  document.querySelectorAll("input[name=engine]").forEach((r) => r.addEventListener("change", () => {
    $("timeRange").value = DEFAULT_TIME[selectedEngine()];
    $("timeOut").textContent = $("timeRange").value;
  }));
  $("timeRange").addEventListener("input", () => { $("timeOut").textContent = $("timeRange").value; });
>>>>>>> origin/main
  $("solveBtn").addEventListener("click", solve);

  $("sampleSelect").addEventListener("change", (e) => { if (e.target.value) loadSample(e.target.value); });
  $("inputFile").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    try { await setInput(await readJsonFile(f), f.name); } catch (err) { showInputError(err.message); }
  });
  $("togglePaste").addEventListener("click", () => {
    const box = $("pasteBox");
    box.hidden = !box.hidden;
    $("togglePaste").setAttribute("aria-expanded", String(!box.hidden));
    if (!box.hidden && state.input) $("pasteArea").value = JSON.stringify(state.input);
  });
  $("pasteApply").addEventListener("click", async () => {
    try { await setInput(JSON.parse($("pasteArea").value), "JSON dán vào"); }
    catch (err) { showInputError(err instanceof SyntaxError ? "JSON không hợp lệ." : err.message); }
  });
  $("solutionFile").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    if (!state.input) { showInputError("Hãy chọn bộ rập (JSON đầu vào) trước khi chấm đáp án."); return; }
    try {
      const solution = await readJsonFile(f);
      const { stats } = await api("/api/check", { input: state.input, solution });
      addRun("upload", solution.placements ? solution : { placements: [] }, stats);
    } catch (err) { showInputError(err.message); }
  });
  $("runsBody").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-i]");
    if (tr) showRun(Number(tr.dataset.i));
  });
  $("runsBody").addEventListener("keydown", (e) => {
    const tr = e.target.closest("tr[data-i]");
    if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); showRun(Number(tr.dataset.i)); }
  });
  $("dlOfficial").addEventListener("click", () => {
    const run = state.runs[state.current];
    if (run) download(run.solution, `${baseName()}.json`);
  });
  $("dlSite").addEventListener("click", async () => {
    const run = state.runs[state.current];
    if (!run) return;
    try { download(await api("/api/site-format", { input: run.input, solution: run.solution }), `${baseName()}_site.json`); }
    catch (err) { showInputError(err.message); }
  });

  try {
    const { names } = await api("/api/samples");
    const sel = $("sampleSelect");
    sel.innerHTML = `<option value="">— chọn bộ mẫu —</option>` + names.map((n) => `<option value="${n}">${n}</option>`).join("");
    if (names.length) await loadSample(names[0]);
  } catch (e) { showInputError(e.message); }
}

init();
