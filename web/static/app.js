"use strict";

// Validated categorical palette (8 slots, fixed order). The 8 largest piece types get a slot;
// smaller types share the neutral "other" fill, and the tooltip always names the exact piece.
const PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const OTHER = "#c9c1b2";
const ENGINE_LABEL = { fast: "Nhanh (solver nền)", strong: "Mạnh (sparrow)", upload: "Tệp tải lên" };
const ENGINE_SHORT = { fast: "Nhanh", strong: "Mạnh", upload: "Tệp tải lên" };
const DEFAULT_TIME = { fast: 20, strong: 110 };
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
  return { x: -PAD.left, y: -(s.W + PAD.top), w: s.L + PAD.left + PAD.right, h: s.W + PAD.top + PAD.bottom };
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

function drawFabric(run) {
  const s = state.summary || { L: 6000, W: 1500 };
  const L = s.L, W = s.W;
  state.fit = fitView();
  if (!state.view || state.view.__forInput !== state.inputName) {
    state.view = { ...state.fit, __forInput: state.inputName };
  }
  const step = niceStep(L);
  let grid = "";
  for (let x = step; x < L; x += step) grid += `<line class="grid-line" x1="${x}" y1="0" x2="${x}" y2="${W}" vector-effect="non-scaling-stroke"/>`;
  for (let y = step; y < W; y += step) grid += `<line class="grid-line" x1="0" y1="${y}" x2="${L}" y2="${y}" vector-effect="non-scaling-stroke"/>`;
  let labels = "";
  for (let x = 0; x <= L; x += step) labels += `<text class="axis-label" x="${x}" y="${55}" text-anchor="middle">${fmtInt(x)}</text>`;
  for (let y = 0; y <= W; y += step) labels += `<text class="axis-label" x="${-18}" y="${-y + 14}" text-anchor="end">${fmtInt(y)}</text>`;
  labels += `<text class="axis-label" x="${L}" y="${125}" text-anchor="end">mm</text>`;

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
    if (e.button !== 0 || !$("progress").hidden) return;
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
  if (!run) return;
  const p = run.solution.placements[Number(el.dataset.i)];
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

/* ------------------------------------------------------------------ solving */

function selectedEngine() { return document.querySelector("input[name=engine]:checked").value; }

async function solve() {
  if (!state.input) { showInputError("Hãy chọn hoặc nạp một bộ rập trước."); return; }
  const engine = selectedEngine();
  const time = Number($("timeRange").value);
  $("solveBtn").disabled = true;
  const prog = $("progress");
  prog.hidden = false;
  $("progressTitle").textContent = `Đang xếp bằng thuật toán ${ENGINE_LABEL[engine]}…`;
  $("progressFill").style.width = "0%";
  $("progressLog").textContent = "";
  $("progressTime").textContent = `0 / ${time} giây`;
  hideTooltip();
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
  setTimeout(() => URL.revokeObjectURL(url), 1000);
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
