# dashboard/mapwidget.py
# The interactive results map: hover, province drill-down, municipality drill-down, ballot tabs, results table.
# It is one self-contained web page (plain HTML, CSS and JavaScript, no outside libraries) that the dashboard
# shows inside a frame. On phones, tapping replaces hovering. No Streamlit in here, so it can be tested alone.
import html as _html
import json

import tally
import ui

_PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--blue:__BLUE__;--ink:#0F2F4F;--mute:#6B7C8D;--line:#E3EAF2}
*{box-sizing:border-box} html,body{margin:0;background:transparent;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink)}
button{font:inherit;cursor:pointer}
.tabs{display:flex;gap:8px;margin:0 0 12px}
.tab{flex:1;padding:11px 8px;border-radius:10px;border:2px solid var(--line);background:#fff;font-weight:700;color:var(--mute)}
.tab[aria-pressed=true]{border-color:var(--blue);color:#fff;background:var(--blue)}
.grid{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);grid-template-areas:"map panel" "cm panel";grid-template-rows:auto 1fr;gap:14px;align-items:start}
#panel,#comments{align-self:stretch}#comments{display:flex;flex-direction:column}
.grid>*{min-width:0}
#mapcard{grid-area:map}#panel{grid-area:panel}#comments{grid-area:cm}
@media (max-width:820px){.grid{grid-template-columns:minmax(0,1fr);grid-template-areas:"map" "panel" "cm";grid-template-rows:auto}}
.card{background:#fff;border-radius:10px;padding:12px 14px;box-shadow:0 1px 4px rgba(15,40,70,.12)}
.toolbar{display:flex;gap:8px;align-items:center;margin-bottom:8px;position:relative}
#back{border:2px solid var(--line);background:#fff;border-radius:8px;padding:8px 12px;font-weight:700;color:var(--blue);white-space:nowrap}
#back:disabled{opacity:.4;cursor:default}
.search{position:relative;flex:1}
#q{width:100%;padding:9px 10px;border:2px solid var(--line);border-radius:8px;font:inherit;font-size:.9rem}
#q:focus{outline:none;border-color:var(--blue)}
#sr{position:absolute;left:0;right:0;top:100%;background:#fff;border-radius:8px;box-shadow:0 6px 18px rgba(15,40,70,.25);z-index:20;display:none;max-height:280px;overflow:auto}
#sr button{display:block;width:100%;text-align:left;border:0;background:none;padding:9px 12px;border-bottom:1px solid #EDF2F7}
#sr button:hover,#sr button:focus{background:#F0F6FC}
#sr small{display:block;color:var(--mute);font-size:.72rem}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
.chip{border:1px solid var(--line);background:#F6F9FC;border-radius:999px;padding:5px 10px;font-size:.76rem;font-weight:600;color:var(--ink)}
.chip[aria-pressed=true]{background:var(--blue);border-color:var(--blue);color:#fff}
.mapbox{position:relative}
svg{width:100%;height:auto;max-height:640px;display:block;background:#F6F9FC;border-radius:8px;touch-action:manipulation}
.a{stroke:#fff;stroke-width:.5;vector-effect:non-scaling-stroke;cursor:pointer;transition:opacity .2s}
.a:hover{stroke:#0F2F4F;stroke-width:1.4}
.a.dim{opacity:.28}
.a.sel{stroke:#0F2F4F;stroke-width:2.2}
.pline{fill:none;stroke:#0F2F4F;stroke-width:1.5;vector-effect:non-scaling-stroke;pointer-events:none;stroke-linejoin:round}
.pline.hot{stroke:#005A96;stroke-width:3.4}
.pline.cur{stroke-width:3}
.pline.dim{opacity:.35}
.pl{font-size:15px;font-weight:700;fill:#0F2F4F;paint-order:stroke;stroke:#fff;stroke-width:3px;pointer-events:none;text-anchor:middle;opacity:.85}
.ml{font-weight:600;fill:#0F2F4F;paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round;pointer-events:none;text-anchor:middle;dominant-baseline:middle}
.ml.cur{font-weight:800;fill:#005A96}
.fb{pointer-events:none}.fb circle{fill:#C62828;stroke:#fff;stroke-width:2}.fb text{fill:#fff;font-weight:800;font-size:14px;text-anchor:middle;dominant-baseline:central}
.stat.alert b{color:#C62828}
#tip{position:absolute;pointer-events:none;background:#0F2F4F;color:#fff;border-radius:8px;padding:7px 10px;font-size:.82rem;line-height:1.35;max-width:230px;display:none;z-index:5;box-shadow:0 2px 8px rgba(0,0,0,.3)}
.legend{display:flex;flex-wrap:wrap;gap:6px 12px;margin-top:10px;font-size:.78rem;color:var(--mute)}
.legend i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.hint{font-size:.78rem;color:var(--mute);margin-top:6px}
.crumbs{display:flex;flex-wrap:wrap;gap:4px;align-items:center;font-size:.85rem;margin-bottom:6px}
.crumbs button{border:0;background:none;color:var(--blue);font-weight:700;padding:2px 0;text-decoration:underline}
.crumbs span{color:var(--mute)}
h2{font-size:1.25rem;margin:2px 0 2px;color:var(--ink)}
.sub{font-size:.8rem;color:var(--mute);margin-bottom:10px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(100px,1fr));gap:8px;margin-bottom:10px}
.stat{background:#F6F9FC;border-radius:8px;padding:8px 10px}
.stat b{display:block;font-size:1.15rem}.stat span{font-size:.68rem;letter-spacing:.05em;text-transform:uppercase;color:var(--mute)}
table{width:100%;border-collapse:collapse}
th{font-size:.66rem;letter-spacing:.05em;text-transform:uppercase;color:var(--mute);text-align:right;padding:4px 3px;font-weight:700}
th.l{text-align:left}
td{padding:4px 3px;border-top:1px solid #EDF2F7;vertical-align:middle;text-align:right;font-variant-numeric:tabular-nums}
td.l{text-align:left}
tr.zero td{opacity:.45}
.lgi{display:inline-block;width:30px;height:30px;background-repeat:no-repeat;background-position:center;background-size:contain;border-radius:6px;vertical-align:middle;margin-right:8px}
.pn{display:inline-block;vertical-align:middle;line-height:1.15}.pn b{display:block;font-size:.92rem}.pn small{display:block;color:var(--mute);font-size:.7rem}
.bar{height:8px;background:#EDF2F7;border-radius:4px;overflow:hidden;min-width:50px}.bar i{display:block;height:100%}
.other{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.other div{flex:1 1 120px;border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:.8rem}
.other b{display:block;font-size:1.05rem}
.empty{padding:14px;text-align:center;color:var(--mute);background:#F6F9FC;border-radius:8px;margin-bottom:8px;font-size:.9rem}
.cm-h{font-size:1.05rem;font-weight:800;color:var(--blue);border-bottom:2px solid var(--line);padding-bottom:8px;margin-bottom:8px}
.ticker{flex:1 1 0;min-height:190px;overflow:hidden;position:relative}
.ticker-track{position:absolute;left:0;right:0;top:0;animation:scrollup var(--dur,40s) linear infinite}
.ticker:hover .ticker-track{animation-play-state:paused}
@keyframes scrollup{from{transform:translateY(0)}to{transform:translateY(-50%)}}
@media (prefers-reduced-motion:reduce){.ticker{overflow-y:auto}.ticker-track{animation:none}}
.cm{padding:8px 0;border-bottom:1px solid #EDF2F7}
.cm-meta{display:block;font-size:.72rem;color:var(--mute);letter-spacing:.04em;text-transform:uppercase;margin-bottom:2px}
.cm-text{font-size:.95rem}
.cm-none{padding:12px 0;color:var(--mute)}
@media (max-width:820px){
  .c-bar,.pn small{display:none}
  .lgi{width:26px;height:26px;margin-right:6px}
  td,th{padding-left:2px;padding-right:2px}
  .pn b{font-size:.85rem}
  svg{max-height:560px}
}
#board{display:none}
#board h3{margin:0 0 8px;font-size:1.05rem;color:var(--ink)} #board .card{margin-bottom:14px}
.note{color:var(--mute);font-size:.8rem;margin:6px 0 0;line-height:1.4} .note-i{color:var(--mute);font-size:.74rem}
.lgwrap{overflow-x:auto} .lg{width:100%;border-collapse:collapse;font-size:.85rem}
.lg th{font-size:.7rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mute);text-align:left;padding:6px 8px;border-bottom:2px solid var(--line)}
.lg td{padding:8px;border-bottom:1px solid var(--line);vertical-align:middle;text-align:left} .lg th.num,.lg td.num{text-align:right;font-variant-numeric:tabular-nums}
.pill{display:inline-block;border-radius:999px;padding:3px 10px;font-size:.74rem;font-weight:800;white-space:nowrap}
.pill.maj{background:#E3F4E6;color:#1B6B2A} .pill.hung{background:#FFF1D6;color:#8A5A00} .pill.none{background:#EEF2F6;color:var(--mute)}
.pdot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
.combo{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:8px 0;border-bottom:1px solid var(--line)}
.cp{display:inline-flex;align-items:center;border:1px solid var(--line);background:#F6F9FC;border-radius:999px;padding:4px 10px;font-size:.8rem;font-weight:700}
.tot{margin-left:auto;font-weight:800;font-size:.85rem}
.meter{position:relative;height:18px;border-radius:9px;background:#E9EFF5;overflow:hidden;margin:12px 0 8px} .meter i{display:block;height:100%;background:var(--blue)} .meter b{position:absolute;top:0;bottom:0;width:3px;background:#C62828}
.picks{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:6px;margin-top:8px}
.picks label{display:flex;align-items:center;gap:8px;border:1px solid var(--line);border-radius:8px;padding:7px 9px;font-size:.84rem;cursor:pointer;background:#fff} .picks label.on{border-color:var(--blue);background:#EAF4FC}
.sel{padding:8px 10px;border:2px solid var(--line);border-radius:8px;font:inherit;font-size:.9rem;background:#fff;max-width:100%}
.clrbtn{border:2px solid var(--line);background:#fff;border-radius:8px;padding:7px 12px;font-weight:700;color:var(--blue);margin-left:10px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px} @media(max-width:800px){.two{grid-template-columns:1fr}}
__LOGOS__
</style></head><body>
<div class="tabs" role="tablist"><button class="tab" id="t0" aria-pressed="true">Provincial ballot</button><button class="tab" id="t1" aria-pressed="false">National ballot</button><button class="tab" id="t2" aria-pressed="false">Status board</button></div>
<div class="grid" id="maingrid">
 <div class="card" id="mapcard">
  <div class="toolbar"><button id="back" disabled>&larr; Back</button><div class="search"><input id="q" type="search" placeholder="Search a municipality" autocomplete="off" aria-label="Search a municipality"><div id="sr"></div></div></div>
  <div class="chips" id="chips"></div>
  <div class="mapbox"><svg id="map" viewBox="0 0 1000 877" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Map of South Africa by municipality"><g id="areas"></g><g id="plines"></g><g id="labels"></g><g id="fraud"></g><g id="mlabels"></g></svg><div id="tip"></div></div>
  <div class="legend" id="legend"></div><div class="hint" id="hint"></div></div>
 <div class="card" id="panel"></div>
 <div class="card" id="comments">__COMMENTS__</div>
</div>
<div id="board"></div>
<script>
const D = __DATA__;
const M = D.map, P = D.parties, R = D.payload, N = R.slots, NS = "http://www.w3.org/2000/svg";
const fmt = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let S = {b:0, prov:null, muni:null};
try { const t = JSON.parse(sessionStorage.getItem("sa-dash") || "{}"); if (t && typeof t === "object") S = Object.assign(S, t); } catch(e) {}
if (![0,1].includes(S.b)) S.b = 0;
S.board = S.board === true;
if (!S.cl || typeof S.cl !== "object" || typeof S.cl.leg !== "string" || !Array.isArray(S.cl.picks)) S.cl = {leg: "nat", picks: []};
S.cl.picks = S.cl.picks.filter(i => Number.isInteger(i) && i >= 0 && i < N);
if (S.prov !== null && !(S.prov >= 0 && S.prov < 9)) S.prov = null;
if (S.muni !== null && !(S.muni >= 0 && S.muni < M.areas.length)) S.muni = null;
if (S.muni !== null && M.areas[S.muni].p !== S.prov) S.muni = null;
const save = () => { try { sessionStorage.setItem("sa-dash", JSON.stringify(S)); } catch(e) {} };

// ---------- numbers
const B = () => R.ballots[String(S.b)];
const zero = () => new Array(N + 2).fill(0);
function row(level, id) { const t = B(); if (level === "nat") return t.nat; if (level === "prov") return t.prov[id]; const m = t.muni[id]; return m === 0 ? zero() : m; }
const valid = r => r.slice(0, N).reduce((a, b) => a + b, 0);
function leader(r) { let bi = -1, bv = 0; for (let i = 0; i < N; i++) if (r[i] > bv) { bv = r[i]; bi = i; } return bi; }
const sumAreas = (f, key) => M.areas.filter(f).reduce((a, x) => a + x[key], 0);
function reg(level, id) {
  const f = level === "nat" ? () => true : level === "prov" ? x => x.p === id : x => x.i === id;
  return {real: sumAreas(f, "reg"), test: sumAreas(f, "test")};
}
function seatsFor(level, id) {
  if (S.b === 1) return level === "nat" ? {s: R.seatsNat, total: R.natSeatTotal, label: "National Assembly seats"} : null;
  if (level === "prov") return {s: R.seatsProv[id], total: R.provSeatTotals[id], label: "Provincial legislature seats"};
  if (level === "nat") { const s = new Array(N).fill(0); R.seatsProv.forEach(p => p.forEach((v, i) => s[i] += v)); return {s, total: R.provSeatTotals.reduce((a, b) => a + b, 0), label: "Seats in all provincial legislatures"}; }
  return null;
}
const levelNow = () => S.muni !== null ? ["muni", S.muni] : S.prov !== null ? ["prov", S.prov] : ["nat", 0];

// ---------- map
const svg = document.getElementById("map"), gA = document.getElementById("areas"), gP = document.getElementById("plines"), gL = document.getElementById("labels"), gM = document.getElementById("mlabels"), gF = document.getElementById("fraud"), tip = document.getElementById("tip");
const F = R.fraud && R.fraud.ok ? R.fraud : null;            // attempted-fraud counts per province (provincial ballot map only)
const fraudTotal = () => F ? F.total.reduce((a, b) => a + b, 0) : 0;
function drawFraud() {                                       // red badge with the number of attempts, on each province
  gF.innerHTML = ""; if (!F || S.b !== 0) return;
  M.provinces.forEach((p, i) => { const n = F.total[i]; if (!n || (S.prov !== null && S.prov !== i)) return;
    const g = document.createElementNS(NS, "g"); g.setAttribute("class", "fb");
    const c = document.createElementNS(NS, "circle"); c.setAttribute("cx", (p.b[0] + p.b[2]) / 2); c.setAttribute("cy", (p.b[1] + p.b[3]) / 2 + 26); c.setAttribute("r", n > 99 ? 17 : 14);
    const t = document.createElementNS(NS, "text"); t.setAttribute("x", (p.b[0] + p.b[2]) / 2); t.setAttribute("y", (p.b[1] + p.b[3]) / 2 + 26); t.textContent = n;
    g.appendChild(c); g.appendChild(t); gF.appendChild(g); }); }
const paths = M.areas.map(a => { const p = document.createElementNS(NS, "path"); p.setAttribute("d", a.d); p.setAttribute("fill-rule", "evenodd"); p.setAttribute("class", "a"); p.dataset.i = a.i; gA.appendChild(p); return p; });
const plines = M.plines.map(x => { const p = document.createElementNS(NS, "path"); p.setAttribute("d", x.d); p.setAttribute("class", "pline"); gP.appendChild(p); return p; });
M.provinces.forEach(p => { const t = document.createElementNS(NS, "text"); t.setAttribute("class", "pl"); t.setAttribute("x", (p.b[0] + p.b[2]) / 2); t.setAttribute("y", (p.b[1] + p.b[3]) / 2); t.textContent = p.n; gL.appendChild(t); });
let vb = [0, 0, M.width, M.height];
function setVB(v) { vb = v; svg.setAttribute("viewBox", v.map(x => x.toFixed(1)).join(" ")); }
function targetVB() { if (S.prov === null) return [0, 0, M.width, M.height]; const b = M.provinces[S.prov].b, pad = 18; return [b[0] - pad, b[1] - pad, b[2] - b[0] + 2 * pad, b[3] - b[1] + 2 * pad]; }
function zoom() { const to = targetVB(), from = vb.slice(), t0 = performance.now(); gM.innerHTML = ""; (function step(now) { const k = Math.min(1, (now - t0) / 260), e = k * (2 - k); setVB(from.map((v, i) => v + (to[i] - v) * e)); if (k < 1) requestAnimationFrame(step); else drawLabels(); })(t0); }
const shortName = n => n.replace(/^City of /i, "").replace(/ (Local )?Municipality$/i, "").replace(/^Dr\.? /i, "Dr ").trim();
function drawLabels() {                      // municipality names (greedy placement so labels never overlap)
  gM.innerHTML = ""; if (S.prov === null) return;
  const width = svg.getBoundingClientRect().width || 400, fs = (width < 520 ? 10.5 : 11.5) / (width / vb[2]);
  const placed = [];
  M.areas.filter(a => a.p === S.prov).sort((a, b) => (a.i === S.muni ? -1 : b.i === S.muni ? 1 : b.sz - a.sz)).forEach(a => {
    let name = shortName(a.n); if (name.length > 18) name = name.slice(0, 17) + "\u2026";
    const w = name.length * fs * 0.56, h = fs * 1.2, x0 = a.lx - w / 2, y0 = a.ly - h / 2;
    if (placed.some(q => x0 < q.x1 && x0 + w > q.x0 && y0 < q.y1 && y0 + h > q.y0)) return;
    placed.push({x0, x1: x0 + w, y0, y1: y0 + h});
    const t = document.createElementNS(NS, "text"); t.setAttribute("class", "ml" + (a.i === S.muni ? " cur" : "")); t.setAttribute("x", a.lx); t.setAttribute("y", a.ly); t.setAttribute("font-size", fs.toFixed(2)); t.textContent = name; gM.appendChild(t); });
}
function paint() {
  paths.forEach((p, i) => { const a = M.areas[i], li = leader(row("muni", i)); p.style.fill = li >= 0 ? P[li].color : "#D9E2EC";
    p.classList.toggle("dim", S.prov !== null && a.p !== S.prov); p.classList.toggle("sel", S.muni === i); });
  plines.forEach((p, i) => { p.classList.toggle("cur", S.prov === i); p.classList.toggle("dim", S.prov !== null && S.prov !== i); p.classList.remove("hot"); });
  gL.style.display = S.prov === null ? "" : "none";
  const led = {}; M.areas.forEach((a, i) => { const li = leader(row("muni", i)); if (li >= 0) led[li] = (led[li] || 0) + 1; });
  const keys = Object.keys(led).sort((a, b) => led[b] - led[a]);
  document.getElementById("legend").innerHTML = keys.map(k => `<span><i style="background:${P[k].color}"></i>${esc(P[k].short)}</span>`).join("") + `<span><i style="background:#D9E2EC"></i>No result</span>`
    + (F && S.b === 0 && fraudTotal() > 0 ? `<span><i style="background:#C62828;border-radius:50%"></i>Attempted fraud (number flagged in that province)</span>` : "");
  drawFraud();
  document.getElementById("hint").textContent = S.prov === null ? "Colour = party with the most votes in each municipality. Hover or tap a municipality, then click to open its province." : "Click a municipality for its results. Use Back or the province buttons to move around.";
  document.getElementById("back").disabled = S.prov === null && S.muni === null;
  document.querySelectorAll(".chip").forEach(c => c.setAttribute("aria-pressed", String((c.dataset.p === "all" && S.prov === null) || (c.dataset.p !== "all" && +c.dataset.p === S.prov))));
}

// ---------- results panel
function panel() {
  const [lv, id] = levelNow(), r = row(lv, id), v = valid(r), sp = r[N], pr = r[N + 1], cast = v + sp + pr, g = reg(lv, id), sl = seatsFor(lv, id);
  const provName = S.prov !== null ? M.provinces[S.prov].n : "";
  let crumbs = `<button data-act="nat">South Africa</button>`;
  if (S.prov !== null) crumbs += `<span>&rsaquo;</span>` + (S.muni !== null ? `<button data-act="prov">${esc(provName)}</button>` : `<b>${esc(provName)}</b>`);
  if (S.muni !== null) crumbs += `<span>&rsaquo;</span><b>${esc(M.areas[S.muni].n)}</b>`;
  const title = lv === "nat" ? "South Africa" : lv === "prov" ? provName : M.areas[id].n;
  const turnout = g.test > 0 ? (Math.min(100, cast / g.test * 100)).toFixed(1) + "%" : "n/a";
  let h = `<div class="crumbs">${crumbs}</div><h2>${esc(title)}</h2><div class="sub">${S.b === 0 ? "Provincial ballot" : "National ballot"}</div>`;
  const fr = F && S.b === 0 && lv !== "muni" ? (lv === "nat" ? {n: fraudTotal(), d: F.deceased.reduce((a, b) => a + b, 0), f: F.foreign.reduce((a, b) => a + b, 0)} : {n: F.total[id], d: F.deceased[id], f: F.foreign[id]}) : null;
  h += `<div class="stats"><div class="stat"><b>${fmt(cast)}</b><span>Ballots cast</span></div><div class="stat"><b>${turnout}</b><span>Turnout (test voters)</span></div><div class="stat"><b>${fmt(g.test)}</b><span>Test voters registered</span></div>${fr ? `<div class="stat alert"><b>${fmt(fr.n)}</b><span>Attempted fraud</span></div>` : ""}</div>`;
  if (fr) h += `<div class="sub">Attempted fraud (deceased or foreign-national ID presented): ${fmt(fr.d)} deceased, ${fmt(fr.f)} foreign national. Flagged for IEC review, not proven.</div>`;
  else if (F && S.b === 0 && lv === "muni") h += `<div class="sub">Attempted fraud is counted per province only. ${esc(M.provinces[S.prov].n)}: ${fmt(F.total[S.prov])}.</div>`;
  h += `<div class="sub">IEC 2026 registered voters in this area: ${fmt(g.real)}</div>`;
  if (v === 0) h += `<div class="empty">No party votes have been counted here yet.</div>`;
  const order = P.map((p, i) => i).sort((a, b) => r[b] - r[a] || a - b);
  const showSeats = !!sl;
  h += `<table><thead><tr><th></th><th class="l">Party</th><th class="c-bar">Support</th><th>Votes</th><th>%</th>${showSeats ? "<th>Seats</th>" : ""}</tr></thead><tbody>`;
  order.forEach(i => { const p = P[i], n = r[i], pct = v ? n / v * 100 : 0, lg = p.logo ? `<span class="lgi lg-${p.logo}"></span>` : `<span class="lgi"></span>`;
    h += `<tr class="${n === 0 ? "zero" : ""}"><td class="l" style="width:1%;white-space:nowrap">${lg}</td><td class="l"><span class="pn"><b>${esc(p.short)}</b><small>${esc(p.name)}</small></span></td>` +
      `<td class="c-bar" style="width:20%"><div class="bar"><i style="width:${pct.toFixed(1)}%;background:${p.color}"></i></div></td><td>${fmt(n)}</td><td>${pct.toFixed(1)}</td>${showSeats ? `<td><b>${sl.s[i]}</b></td>` : ""}</tr>`; });
  h += `</tbody></table>`;
  if (showSeats) h += `<div class="sub" style="margin-top:6px">${sl.label}: ${sl.total}. Quota and largest remainder method.</div>`;
  const pc = x => cast ? (x / cast * 100).toFixed(1) + "%" : "0%";
  const dnv = g.test > 0 ? Math.max(0, g.test - cast) : null;
  const dnvPct = dnv !== null ? (dnv / g.test * 100).toFixed(1) + "%" : "";
  h += `<div class="other"><div><b>${fmt(sp)}</b>Spoilt ballots (${pc(sp)})</div><div><b>${fmt(pr)}</b>No vote, in protest (${pc(pr)})</div>${dnv !== null ? `<div><b>${fmt(dnv)}</b>Did not vote (${dnvPct})</div>` : ""}</div>`;
  h += `<div class="sub" style="margin-top:8px">Spoilt and protest ballots are shown separately. They are not party votes and never add to any party. Spoilt and protest percentages are shares of the ballots cast on THIS ballot; "did not vote" is a share of the test voters registered here.</div>`;
  h += `<div class="sub">These figures are for this ballot only (${S.b === 0 ? "provincial" : "national"}). The headline cards at the top of the page add the provincial and national ballots together and show the split.</div>`;
  const sa = B().setAside; if (sa) h += `<div class="sub">${fmt(sa)} earlier ballot(s) set aside by an official re-vote.</div>`;
  document.getElementById("panel").innerHTML = h;
}

// ---------- tooltip, hover highlight, clicks
function tipFor(i, nationalLevel) { const a = M.areas[i], r = row("muni", i), li = leader(r), v = valid(r);
  return `<b>${esc(a.n)}</b><br>${esc(M.provinces[a.p].n)} (${esc(a.c)})<br>` + (li >= 0 ? `${esc(P[li].short)}: ${fmt(r[li])} votes (${(r[li] / v * 100).toFixed(0)}%)` : "No votes yet") + (F && S.b === 0 && F.total[a.p] ? `<br><span style="color:#FFB4AB">Attempted fraud in ${esc(M.provinces[a.p].n)}: ${F.total[a.p]}</span>` : "") + (nationalLevel ? `<br><i>Click to open ${esc(M.provinces[a.p].n)}</i>` : ""); }
function showTip(i, x, y) { const box = tip.parentElement.getBoundingClientRect(); tip.innerHTML = tipFor(i, S.prov === null || M.areas[i].p !== S.prov); tip.style.display = "block";
  tip.style.left = Math.min(box.width - 240, Math.max(4, x - box.left + 12)) + "px"; tip.style.top = Math.max(4, y - box.top + 12) + "px"; }
function hotProvince(p) { plines.forEach((l, i) => l.classList.toggle("hot", p === i && S.prov === null)); }
gA.addEventListener("pointermove", e => { const p = e.target.closest(".a"); if (p) { showTip(+p.dataset.i, e.clientX, e.clientY); hotProvince(M.areas[+p.dataset.i].p); } });
gA.addEventListener("pointerleave", () => { tip.style.display = "none"; hotProvince(-1); });
function choose(prov, muni) { S.prov = prov; S.muni = muni; update(true); }
gA.addEventListener("click", e => { const p = e.target.closest(".a"); if (!p) return; const i = +p.dataset.i, a = M.areas[i];
  if (S.prov === null || a.p !== S.prov) choose(a.p, null); else choose(a.p, S.muni === i ? null : i); showTip(i, e.clientX, e.clientY); });
document.getElementById("panel").addEventListener("click", e => { const b = e.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "nat") choose(null, null); else choose(S.prov, null); });
document.getElementById("back").addEventListener("click", () => { if (S.muni !== null) choose(S.prov, null); else if (S.prov !== null) choose(null, null); });
const chips = document.getElementById("chips");
chips.innerHTML = `<button class="chip" data-p="all">All provinces</button>` + M.provinces.map(p => `<button class="chip" data-p="${p.i}">${esc(p.n)}</button>`).join("");
chips.addEventListener("click", e => { const c = e.target.closest(".chip"); if (!c) return; if (c.dataset.p === "all") choose(null, null); else choose(+c.dataset.p, null); });
[0, 1].forEach(k => document.getElementById("t" + k).addEventListener("click", () => { S.board = false; S.b = k; update(false); }));
document.getElementById("t2").addEventListener("click", () => { S.board = true; update(false); });

// ---------- search (municipalities and provinces)
const q = document.getElementById("q"), sr = document.getElementById("sr");
const index = M.areas.map(a => ({kind: "m", i: a.i, label: a.n, sub: `${M.provinces[a.p].n} | ${a.c}`, key: `${a.n} ${a.c} ${M.provinces[a.p].n}`.toLowerCase(), start: a.n.toLowerCase()}))
  .concat(M.provinces.map(p => ({kind: "p", i: p.i, label: p.n, sub: "Province", key: p.n.toLowerCase(), start: p.n.toLowerCase()})));
function search() { const t = q.value.trim().toLowerCase(); if (!t) { sr.style.display = "none"; return; }
  const hits = index.filter(x => x.key.includes(t)).sort((a, b) => (b.start.startsWith(t) - a.start.startsWith(t)) || (a.kind === "p" ? -1 : 1) - (b.kind === "p" ? -1 : 1)).slice(0, 8);
  sr.innerHTML = hits.length ? hits.map(x => `<button data-k="${x.kind}" data-i="${x.i}">${esc(x.label)}<small>${esc(x.sub)}</small></button>`).join("") : `<button disabled>No match<small>Try a municipality name or code</small></button>`;
  sr.style.display = "block"; }
q.addEventListener("input", search);
q.addEventListener("keydown", e => { if (e.key === "Enter") { const b = sr.querySelector("button[data-k]"); if (b) b.click(); } if (e.key === "Escape") { sr.style.display = "none"; } });
sr.addEventListener("click", e => { const b = e.target.closest("button[data-k]"); if (!b) return; const i = +b.dataset.i;
  if (b.dataset.k === "p") choose(i, null); else choose(M.areas[i].p, i); q.value = ""; sr.style.display = "none"; });
document.addEventListener("click", e => { if (!e.target.closest(".search")) sr.style.display = "none"; });

// ---------- status board (third tab): hung legislatures, coalition arithmetic, contested areas, re-votes
const BALLOT_NAME = ["Provincial ballot", "National ballot", "Both ballots"];
const CLOSE_PP = 2, CLOSE_MIN_VALID = 10;               // "close result" = top two within 2 percentage points, with at least 10 valid votes
const byCode = {}; M.areas.forEach(a => { byCode[a.c] = a; });
const legs = () => [{k: "nat", name: "National Assembly", seats: R.seatsNat, total: R.natSeatTotal}]
  .concat(M.provinces.map((p, i) => ({k: "p" + i, name: p.n + " legislature", seats: R.seatsProv[i], total: R.provSeatTotals[i]})));
const majOf = t => Math.floor(t / 2) + 1;
function legInfo(l) { const sum = l.seats.reduce((a, b) => a + b, 0); let bi = -1, bv = 0; l.seats.forEach((v, i) => { if (v > bv) { bv = v; bi = i; } });
  const maj = majOf(l.total); return {sum, bi, bv, maj, state: sum === 0 ? "none" : bv >= maj ? "majority" : "hung"}; }
const pdot = i => P[i] ? `<span class="pdot" style="background:${P[i].color}"></span>` : "";
const pname = i => P[i] ? esc(P[i].short) : "?";
const curLeg = () => legs().find(l => l.k === S.cl.leg) || legs()[0];

function coalitions(l) {
  const info = legInfo(l); if (info.state === "none") return {kind: "none"}; if (info.state === "majority") return {kind: "single", info};
  const ps = l.seats.map((v, i) => ({i, v})).filter(x => x.v > 0).sort((a, b) => b.v - a.v).slice(0, 10), maj = info.maj, out = [];
  for (let a = 0; a < ps.length; a++) for (let b = a + 1; b < ps.length; b++) { const t = ps[a].v + ps[b].v; if (t >= maj) out.push({t, ids: [ps[a].i, ps[b].i]}); }
  for (let a = 0; a < ps.length; a++) for (let b = a + 1; b < ps.length; b++) for (let c = b + 1; c < ps.length; c++) {
    const t = ps[a].v + ps[b].v + ps[c].v;
    if (t >= maj && ps[a].v + ps[b].v < maj && ps[a].v + ps[c].v < maj && ps[b].v + ps[c].v < maj) out.push({t, ids: [ps[a].i, ps[b].i, ps[c].i]}); }
  out.sort((x, y) => x.ids.length - y.ids.length || x.t - y.t);
  return {kind: "list", info, total: out.length, list: out.slice(0, 10)};
}

function closeResults() {
  const out = [];
  [0, 1].forEach(b => { const t = R.ballots[String(b)]; t.muni.forEach((m, i) => { if (m === 0) return;
    const v = valid(m); if (v < CLOSE_MIN_VALID) return;
    const r = m.slice(0, N).map((x, k) => ({k, x})).sort((p, q) => q.x - p.x); if (r[0].x === 0 || r.length < 2) return;
    const pp = (r[0].x - r[1].x) / v * 100; if (pp <= CLOSE_PP) out.push({b, i, a: r[0], c: r[1], pp, v}); }); });
  return out.sort((x, y) => x.pp - y.pp).slice(0, 15);
}

function renderBoard() {
  const L = legs(), el = document.getElementById("board");
  const rows = L.map(l => { const f = legInfo(l); let st;
    if (f.state === "none") st = '<span class="pill none">No results yet</span>';
    else if (f.state === "majority") st = `<span class="pill maj">Majority: ${pname(f.bi)}</span>`;
    else st = `<span class="pill hung">Hung</span> <span class="note-i">largest party is ${f.maj - f.bv} short</span>`;
    return `<tr data-act="leg" data-k="${l.k}" style="cursor:pointer"><td><b>${esc(l.name)}</b></td><td class="num">${fmt(l.total)}</td><td class="num">${fmt(f.maj)}</td><td>${f.bi >= 0 ? pdot(f.bi) + pname(f.bi) + " (" + fmt(f.bv) + ")" : "-"}</td><td>${st}</td></tr>`; }).join("");
  const cur = curLeg(), ci = legInfo(cur), co = coalitions(cur);
  let combos;
  if (co.kind === "none") combos = '<p class="note">No results yet for this legislature.</p>';
  else if (co.kind === "single") combos = `<p class="note"><b>${pname(ci.bi)}</b> already has a majority on its own (${fmt(ci.bv)} of ${fmt(cur.total)} seats, ${fmt(ci.maj)} needed), so no combination is needed.</p>`;
  else if (!co.list.length) combos = `<p class="note">With up to 3 of the largest parties, no combination reaches ${fmt(ci.maj)} seats.</p>`;
  else combos = co.list.map(c => `<div class="combo">${c.ids.map(i => `<span class="cp">${pdot(i)}${pname(i)} ${fmt(cur.seats[i])}</span>`).join("<span>+</span>")}<span class="tot">= ${fmt(c.t)} seats (${c.t - ci.maj >= 0 ? "+" : ""}${fmt(c.t - ci.maj)} over the majority)</span></div>`).join("")
    + `<p class="note">${co.total > co.list.length ? "Showing " + co.list.length + " of " + co.total + " combinations. " : ""}Fewest parties first, then the smallest majority.</p>`;
  const opts = L.map(l => `<option value="${l.k}"${l.k === cur.k ? " selected" : ""}>${esc(l.name)}</option>`).join("");
  const cand = cur.seats.map((v, i) => ({i, v})).filter(x => x.v > 0).sort((a, b) => b.v - a.v);
  S.cl.picks = S.cl.picks.filter(i => cand.some(x => x.i === i));
  const mine = S.cl.picks.reduce((a, i) => a + cur.seats[i], 0), maj = ci.maj, pct = Math.min(100, mine / cur.total * 100), mk = maj / cur.total * 100;
  const verdict = !S.cl.picks.length ? "Tick the parties you want to combine." : mine >= maj ? `Reaches a majority: ${fmt(mine)} seats (${fmt(maj)} needed, ${fmt(mine - maj)} to spare).` : `Short of a majority by ${fmt(maj - mine)} seats (${fmt(mine)} of ${fmt(maj)} needed).`;
  const picks = cand.length ? `<div class="picks">${cand.map(x => `<label class="${S.cl.picks.includes(x.i) ? "on" : ""}"><input type="checkbox" data-pk="${x.i}"${S.cl.picks.includes(x.i) ? " checked" : ""}> ${pdot(x.i)}<span>${pname(x.i)} <b>${fmt(x.v)}</b></span></label>`).join("")}</div>` : '<p class="note">No seats allocated yet.</p>';

  const close = closeResults();
  const closeHtml = close.length ? `<div class="lgwrap"><table class="lg"><tr><th>Area</th><th>Ballot</th><th>Top two parties</th><th class="num">Gap</th></tr>${close.map(c =>
    `<tr><td><b>${esc(M.areas[c.i].n)}</b><br><small class="note-i">${esc(M.provinces[M.areas[c.i].p].n)}</small></td><td>${BALLOT_NAME[c.b]}</td><td>${pdot(c.a.k)}${pname(c.a.k)} ${fmt(c.a.x)}<br>${pdot(c.c.k)}${pname(c.c.k)} ${fmt(c.c.x)}</td><td class="num">${fmt(c.a.x - c.c.x)} votes<br><small class="note-i">${c.pp.toFixed(1)} points</small></td></tr>`).join("")}</table></div>`
    : `<p class="note">No area is within ${CLOSE_PP} percentage points yet (areas need at least ${CLOSE_MIN_VALID} valid votes to count).</p>`;
  const D2 = R.disputes || {ok: false, items: []}, ST = {under_review: "Under review", re_vote_ordered: "Re-vote ordered", resolved: "Resolved"};
  const disp = !D2.ok ? '<p class="note">Dispute flags are not available right now.</p>' : D2.items.length ? `<div class="lgwrap"><table class="lg"><tr><th>Area</th><th>Ballot</th><th>Status</th><th>Note</th></tr>${D2.items.map(d => { const a = byCode[d.code];
    return `<tr><td><b>${esc(a ? a.n : d.code)}</b>${a ? `<br><small class="note-i">${esc(M.provinces[a.p].n)}</small>` : ""}</td><td>${BALLOT_NAME[d.ballot] || ""}</td><td><span class="pill ${d.status === "resolved" ? "maj" : "hung"}">${ST[d.status] || esc(d.status)}</span></td><td>${esc(d.note)}</td></tr>`; }).join("")}</table></div>` : '<p class="note">No area is currently marked as contested.</p>';
  const rv = (R.revotes || []);
  const rvHtml = rv.length ? `<div class="lgwrap"><table class="lg"><tr><th>Area</th><th>Ballot</th><th>Round</th><th>Recorded in block</th></tr>${rv.map(r => { const a = M.areas[r.m];
    return `<tr><td><b>${esc(a ? a.n : "Area " + r.m)}</b>${a ? `<br><small class="note-i">${esc(M.provinces[a.p].n)}</small>` : ""}</td><td>${BALLOT_NAME[r.b] || ""}</td><td>Round ${r.r}</td><td>${fmt(r.blk)}</td></tr>`; }).join("")}</table></div>`
    + `<p class="note">In a re-vote area, votes from earlier rounds stay on the public record but are no longer counted (${fmt(R.ballots["0"].setAside + R.ballots["1"].setAside)} ballots set aside so far).</p>` : '<p class="note">No re-vote has been opened.</p>';

  el.innerHTML = `
  <div class="card"><h3>Legislatures: majority or hung?</h3>
    <div class="lgwrap"><table class="lg"><tr><th>Legislature</th><th class="num">Seats</th><th class="num">Majority</th><th>Largest party</th><th>Status</th></tr>${rows}</table></div>
    <p class="note">A legislature is hung when no party holds more than half the seats. Click a row to look at it below. The National Assembly uses the simplified 400-seat rule of this prototype.</p></div>
  <div class="card"><h3>Coalition arithmetic</h3>
    <label class="note" for="cl-leg">Legislature: </label><select class="sel" id="cl-leg">${opts}</select>
    <h4 style="margin:14px 0 4px">Combinations that would reach a majority</h4>${combos}
    <h4 style="margin:16px 0 2px">Build your own combination</h4>${picks}
    <div class="meter"><i style="width:${pct}%"></i><b style="left:${mk}%" title="Majority"></b></div>
    <div><b>${verdict}</b><button class="clrbtn" data-act="clear">Clear</button></div>
    <p class="note">Arithmetic only. It shows what the seat numbers allow, not which parties will or should work together.</p></div>
  <div class="two">
    <div class="card"><h3>Close results</h3>${closeHtml}</div>
    <div class="card"><h3>Areas under dispute</h3>${disp}</div></div>
  <div class="card"><h3>Re-votes</h3>${rvHtml}</div>
  <div class="note" style="margin:4px 2px 10px">Results are shown for provinces and municipalities only. Ward-level results are not available by design, to protect voter anonymity.</div>`;
  save(); fit();
}
const boardEl = document.getElementById("board");
boardEl.addEventListener("change", e => { const t = e.target;
  if (t.id === "cl-leg") { S.cl.leg = t.value; S.cl.picks = []; renderBoard(); }
  else if (t.dataset && t.dataset.pk !== undefined) { const i = +t.dataset.pk, k = S.cl.picks.indexOf(i); if (k >= 0) S.cl.picks.splice(k, 1); else S.cl.picks.push(i); renderBoard(); } });
boardEl.addEventListener("click", e => { const b = e.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "clear") { S.cl.picks = []; renderBoard(); }
  else if (b.dataset.act === "leg") { S.cl.leg = b.dataset.k; S.cl.picks = []; renderBoard(); } });

function update(animate) { save();
  [0, 1].forEach(k => document.getElementById("t" + k).setAttribute("aria-pressed", String(!S.board && S.b === k)));
  document.getElementById("t2").setAttribute("aria-pressed", String(S.board));
  document.getElementById("maingrid").style.display = S.board ? "none" : "";
  document.getElementById("board").style.display = S.board ? "block" : "none";
  if (S.board) { renderBoard(); fit(); return; }
  paint(); panel(); if (animate) zoom(); else { setVB(targetVB()); drawLabels(); } fit(); }
// Streamlit reserves a fixed height for this frame, so we resize the frame AND the boxes around it to our real content height.
// We measure the page's own content (never the frame, which would make it grow forever) and only act when it really changed.
let lastH = 0, lastW = window.innerWidth;
function fit() { try { const f = window.frameElement; if (!f) return;
  const h = Math.ceil(document.body.getBoundingClientRect().height) + 2;
  if (Math.abs(h - lastH) < 2) return; lastH = h;
  const px = h + "px"; f.style.height = px; f.setAttribute("height", px);
  let el = f.parentElement; for (let i = 0; i < 4 && el; i++) { el.style.height = px; if (/element-container|stElementContainer/i.test((el.getAttribute("data-testid") || "") + " " + el.className)) break; el = el.parentElement; } } catch(e) {} }
window.addEventListener("resize", () => { if (window.innerWidth !== lastW) { lastW = window.innerWidth; drawLabels(); } fit(); });
if (window.ResizeObserver) new ResizeObserver(fit).observe(document.body);
update(false);
</script></body></html>"""


def comments_card(comments, status="ok"):
    """Scrolling list of protest comments (shown automatically, province only, never the municipality)."""
    head = '<div class="cm-h">What voters who chose "no vote" are saying</div>'
    note = ('<div class="hint">Comments appear exactly as written, with the province only. Voters stay anonymous. '
            'Hover to pause.</div>')
    if status == "not_configured":
        return head + '<div class="cm-none">Comments are not switched on for this dashboard yet.</div>'
    if status == "key_rejected":
        return head + '<div class="cm-none">Comments could not be loaded: Supabase did not accept the access key in the dashboard settings.</div>'
    if status == "not_found":
        return head + '<div class="cm-none">Comments could not be loaded: the comments view was not found in the database.</div>'
    if status == "unreachable":
        return head + '<div class="cm-none">Comments could not be loaded just now. Trying again automatically.</div>'
    if not comments:
        return head + '<div class="cm-none">No comments yet.</div>' + note
    ballot = {0: "Provincial ballot", 1: "National ballot", 2: "Both ballots"}
    items = "".join(
        f'<div class="cm"><span class="cm-meta">{_html.escape(str(c.get("province", "")))} | {ballot.get(c.get("ballot_type"), "")}</span>'
        f'<div class="cm-text">{_html.escape(str(c.get("comment", "")))}</div></div>' for c in comments)
    duration = max(20, 6 * len(comments))
    return head + f'<div class="ticker" style="--dur:{duration}s"><div class="ticker-track">{items}{items}</div></div>' + note


def build_html(state, party_slots=None, comments=None, comment_status="ok", fraud=None, ticker="", revotes=None, disputes=None):
    """The complete map page for the current results, as one HTML string."""
    slots = party_slots or state["party_slots"]
    data = {"map": tally.areas(), "parties": ui.party_list(slots), "payload": tally.widget_payload(state, fraud, revotes, disputes)}
    blob = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    page = (_PAGE.replace("__BLUE__", ui.IEC_BLUE).replace("__LOGOS__", ui.logo_css())
            .replace("__COMMENTS__", comments_card(comments or [], comment_status)).replace("__DATA__", blob))
    if ticker:  # the voting-hours script (keeps the banner's light and countdown live); it draws nothing itself
        page = page.replace("</body>", "<script>" + ticker.replace("</", "<\\/") + "</script></body>")
    return page
