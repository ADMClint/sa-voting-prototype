# dashboard/mapwidget.py
# The interactive results map: hover, province drill-down, municipality drill-down, ballot tabs, results table.
# It is one self-contained web page (plain HTML, CSS and JavaScript, no outside libraries) that the dashboard
# shows inside a frame. On phones, tapping replaces hovering. No Streamlit in here, so it can be tested alone.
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
.grid{display:grid;grid-template-columns:minmax(300px,1.2fr) minmax(300px,1fr);gap:14px;align-items:start}
@media (max-width:820px){.grid{grid-template-columns:1fr}}
.card{background:#fff;border-radius:10px;padding:12px 14px;box-shadow:0 1px 4px rgba(15,40,70,.12)}
.mapbox{position:relative}
svg{width:100%;height:auto;max-height:640px;display:block;background:#F6F9FC;border-radius:8px}
.a{stroke:#fff;stroke-width:.5;vector-effect:non-scaling-stroke;cursor:pointer;transition:opacity .2s}
.a:hover{stroke:#0F2F4F;stroke-width:1.4}
.a.dim{opacity:.28}
.a.sel{stroke:#0F2F4F;stroke-width:2.2}
.pl{font-size:15px;font-weight:700;fill:#0F2F4F;paint-order:stroke;stroke:#fff;stroke-width:3px;pointer-events:none;text-anchor:middle;opacity:.8}
#tip{position:absolute;pointer-events:none;background:#0F2F4F;color:#fff;border-radius:8px;padding:7px 10px;font-size:.82rem;line-height:1.35;max-width:230px;display:none;z-index:5;box-shadow:0 2px 8px rgba(0,0,0,.3)}
.legend{display:flex;flex-wrap:wrap;gap:6px 12px;margin-top:10px;font-size:.78rem;color:var(--mute)}
.legend i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.hint{font-size:.78rem;color:var(--mute);margin-top:6px}
.crumbs{display:flex;flex-wrap:wrap;gap:4px;align-items:center;font-size:.85rem;margin-bottom:6px}
.crumbs button{border:0;background:none;color:var(--blue);font-weight:700;padding:2px 0;text-decoration:underline}
.crumbs span{color:var(--mute)}
h2{font-size:1.25rem;margin:2px 0 2px;color:var(--ink)}
.sub{font-size:.8rem;color:var(--mute);margin-bottom:10px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px;margin-bottom:10px}
.stat{background:#F6F9FC;border-radius:8px;padding:8px 10px}
.stat b{display:block;font-size:1.15rem}.stat span{font-size:.7rem;letter-spacing:.06em;text-transform:uppercase;color:var(--mute)}
table{width:100%;border-collapse:collapse}
th{font-size:.68rem;letter-spacing:.06em;text-transform:uppercase;color:var(--mute);text-align:right;padding:4px 4px;font-weight:700}
th:nth-child(1),th:nth-child(2){text-align:left}
td{padding:6px 4px;border-top:1px solid #EDF2F7;vertical-align:middle;text-align:right;font-variant-numeric:tabular-nums}
td.p{text-align:left}
tr.zero td{opacity:.45}
.lgi{display:inline-block;width:34px;height:34px;background-repeat:no-repeat;background-position:center;background-size:contain;border-radius:6px;vertical-align:middle;margin-right:8px}
.pn{display:inline-block;vertical-align:middle;line-height:1.15}.pn b{display:block;font-size:.92rem}.pn small{display:block;color:var(--mute);font-size:.7rem}
.bar{height:8px;background:#EDF2F7;border-radius:4px;overflow:hidden;min-width:60px}.bar i{display:block;height:100%}
.other{display:flex;gap:10px;margin-top:10px}
.other div{flex:1;border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:.82rem}
.other b{display:block;font-size:1.05rem}
.empty{padding:14px;text-align:center;color:var(--mute);background:#F6F9FC;border-radius:8px;margin-bottom:8px;font-size:.9rem}
.lg-pad{}
__LOGOS__
</style></head><body>
<div class="tabs" role="tablist"><button class="tab" id="t0" aria-pressed="true">Provincial ballot</button><button class="tab" id="t1" aria-pressed="false">National ballot</button></div>
<div class="grid">
 <div class="card mapbox"><svg id="map" viewBox="0 0 1000 877" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Map of South Africa by municipality"><g id="areas"></g><g id="labels"></g></svg><div id="tip"></div>
  <div class="legend" id="legend"></div><div class="hint" id="hint"></div></div>
 <div class="card" id="panel"></div>
</div>
<script>
const D = __DATA__;
const M = D.map, P = D.parties, R = D.payload, N = R.slots, NS = "http://www.w3.org/2000/svg";
const fmt = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let S = {b:0, prov:null, muni:null};
try { const t = JSON.parse(sessionStorage.getItem("sa-dash") || "{}"); if (t && typeof t === "object") S = Object.assign(S, t); } catch(e) {}
if (![0,1].includes(S.b)) S.b = 0;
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
const svg = document.getElementById("map"), gA = document.getElementById("areas"), gL = document.getElementById("labels"), tip = document.getElementById("tip");
const paths = M.areas.map(a => { const p = document.createElementNS(NS, "path"); p.setAttribute("d", a.d); p.setAttribute("fill-rule", "evenodd"); p.setAttribute("class", "a"); p.dataset.i = a.i; gA.appendChild(p); return p; });
M.provinces.forEach(p => { const t = document.createElementNS(NS, "text"); t.setAttribute("class", "pl"); t.setAttribute("x", (p.b[0] + p.b[2]) / 2); t.setAttribute("y", (p.b[1] + p.b[3]) / 2); t.textContent = p.n; gL.appendChild(t); });
let vb = [0, 0, M.width, M.height];
function setVB(v) { vb = v; svg.setAttribute("viewBox", v.map(x => x.toFixed(1)).join(" ")); }
function targetVB() { if (S.prov === null) return [0, 0, M.width, M.height]; const b = M.provinces[S.prov].b, pad = 18; return [b[0] - pad, b[1] - pad, b[2] - b[0] + 2 * pad, b[3] - b[1] + 2 * pad]; }
function zoom() { const to = targetVB(), from = vb.slice(), t0 = performance.now(); (function step(now) { const k = Math.min(1, (now - t0) / 260), e = k * (2 - k); setVB(from.map((v, i) => v + (to[i] - v) * e)); if (k < 1) requestAnimationFrame(step); })(t0); }
function paint() {
  paths.forEach((p, i) => { const a = M.areas[i], li = leader(row("muni", i)); p.style.fill = li >= 0 ? P[li].color : "#D9E2EC";
    p.classList.toggle("dim", S.prov !== null && a.p !== S.prov); p.classList.toggle("sel", S.muni === i); });
  gL.style.display = S.prov === null ? "" : "none";
  const led = {}; M.areas.forEach((a, i) => { const li = leader(row("muni", i)); if (li >= 0) led[li] = (led[li] || 0) + 1; });
  const keys = Object.keys(led).sort((a, b) => led[b] - led[a]);
  document.getElementById("legend").innerHTML = keys.map(k => `<span><i style="background:${P[k].color}"></i>${esc(P[k].short)}</span>`).join("") + `<span><i style="background:#D9E2EC"></i>No result</span>`;
  document.getElementById("hint").textContent = S.prov === null ? "Colour = party with the most votes in each municipality. Hover or tap a municipality; click to open its province." : "Click a municipality for its results. Use the links above the results to go back.";
}

// ---------- results panel
function panel() {
  const [lv, id] = levelNow(), r = row(lv, id), v = valid(r), sp = r[N], pr = r[N + 1], cast = v + sp + pr, g = reg(lv, id), sl = seatsFor(lv, id);
  const provName = S.prov !== null ? M.provinces[S.prov].n : "";
  let crumbs = `<button data-act="nat">South Africa</button>`;
  if (S.prov !== null) crumbs += `<span>&rsaquo;</span>` + (S.muni !== null ? `<button data-act="prov">${esc(provName)}</button>` : `<b>${esc(provName)}</b>`);
  if (S.muni !== null) crumbs += `<span>&rsaquo;</span><b>${esc(M.areas[S.muni].n)}</b>`;
  const title = lv === "nat" ? "South Africa" : lv === "prov" ? provName : M.areas[id].n;
  const ballotName = S.b === 0 ? "Provincial ballot" : "National ballot";
  const turnout = g.test > 0 ? (Math.min(100, cast / g.test * 100)).toFixed(1) + "%" : "n/a";
  let h = `<div class="crumbs">${crumbs}</div><h2>${esc(title)}</h2><div class="sub">${ballotName}${S.b === 1 && lv !== "nat" ? "" : ""}</div>`;
  h += `<div class="stats"><div class="stat"><b>${fmt(cast)}</b><span>Ballots cast</span></div><div class="stat"><b>${turnout}</b><span>Turnout (test voters)</span></div><div class="stat"><b>${fmt(g.test)}</b><span>Test voters registered</span></div></div>`;
  h += `<div class="sub">IEC 2026 registered voters in this area: ${fmt(g.real)}</div>`;
  if (v === 0) h += `<div class="empty">No party votes have been counted here yet.</div>`;
  const order = P.map((p, i) => i).sort((a, b) => r[b] - r[a] || a - b);
  const showSeats = !!sl;
  h += `<table><thead><tr><th></th><th>Party</th><th>Support</th><th>Votes</th><th>%</th>${showSeats ? "<th>Seats</th>" : ""}</tr></thead><tbody>`;
  order.forEach((i, rank) => { const p = P[i], n = r[i], pct = v ? n / v * 100 : 0, lg = p.logo ? `<span class="lgi lg-${p.logo}"></span>` : `<span class="lgi"></span>`;
    h += `<tr class="${n === 0 ? "zero" : ""}"><td class="p" style="width:46px">${lg}</td><td class="p"><span class="pn"><b>${esc(p.short)}</b><small>${esc(p.name)}</small></span></td>` +
      `<td style="width:22%"><div class="bar"><i style="width:${pct.toFixed(1)}%;background:${p.color}"></i></div></td><td>${fmt(n)}</td><td>${pct.toFixed(1)}</td>${showSeats ? `<td><b>${sl.s[i]}</b></td>` : ""}</tr>`; });
  h += `</tbody></table>`;
  if (showSeats) h += `<div class="sub" style="margin-top:6px">${sl.label}: ${sl.total}. Quota and largest remainder method.</div>`;
  const pc = x => cast ? (x / cast * 100).toFixed(1) + "%" : "0%";
  const dnv = g.test > 0 ? Math.max(0, g.test - cast) : null;
  h += `<div class="other"><div><b>${fmt(sp)}</b>Spoilt ballots (${pc(sp)})</div><div><b>${fmt(pr)}</b>No vote, in protest (${pc(pr)})</div>${dnv !== null ? `<div><b>${fmt(dnv)}</b>Did not vote</div>` : ""}</div>`;
  h += `<div class="sub" style="margin-top:8px">Spoilt and protest ballots are shown separately. They are not party votes and never add to any party.</div>`;
  const sa = B().setAside; if (sa) h += `<div class="sub">${fmt(sa)} earlier ballot(s) set aside by an official re-vote.</div>`;
  document.getElementById("panel").innerHTML = h;
}

// ---------- tooltip + clicks
function tipFor(i) { const a = M.areas[i], r = row("muni", i), li = leader(r), v = valid(r);
  return `<b>${esc(a.n)}</b><br>${esc(M.provinces[a.p].n)}<br>` + (li >= 0 ? `${esc(P[li].short)}: ${fmt(r[li])} votes (${(r[li] / v * 100).toFixed(0)}%)` : "No votes yet"); }
function showTip(i, x, y) { const box = tip.parentElement.getBoundingClientRect(); tip.innerHTML = tipFor(i); tip.style.display = "block";
  tip.style.left = Math.min(box.width - 240, Math.max(4, x - box.left + 12)) + "px"; tip.style.top = Math.max(4, y - box.top + 12) + "px"; }
gA.addEventListener("pointermove", e => { const p = e.target.closest(".a"); if (p) showTip(+p.dataset.i, e.clientX, e.clientY); });
gA.addEventListener("pointerleave", () => { tip.style.display = "none"; });
gA.addEventListener("click", e => { const p = e.target.closest(".a"); if (!p) return; const i = +p.dataset.i, a = M.areas[i];
  if (S.prov === null || a.p !== S.prov) { S.prov = a.p; S.muni = null; } else { S.muni = S.muni === i ? null : i; }
  update(true); showTip(i, e.clientX, e.clientY); });
document.getElementById("panel").addEventListener("click", e => { const b = e.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "nat") { S.prov = null; S.muni = null; } else if (b.dataset.act === "prov") { S.muni = null; } update(true); });
[0, 1].forEach(k => document.getElementById("t" + k).addEventListener("click", () => { S.b = k; update(false); }));

function update(animate) { save(); [0, 1].forEach(k => document.getElementById("t" + k).setAttribute("aria-pressed", String(S.b === k))); paint(); panel(); if (animate) zoom(); else setVB(targetVB()); fit(); }
function fit() { try { if (window.frameElement) window.frameElement.style.height = (document.documentElement.scrollHeight + 4) + "px"; } catch(e) {} }
window.addEventListener("resize", fit);
update(false);
</script></body></html>"""


def build_html(state, party_slots=None):
    """The complete map page for the current results, as one HTML string."""
    slots = party_slots or state["party_slots"]
    data = {"map": tally.areas(), "parties": ui.party_list(slots), "payload": tally.widget_payload(state)}
    blob = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    return (_PAGE.replace("__BLUE__", ui.IEC_BLUE).replace("__LOGOS__", ui.logo_css())
            .replace("__DATA__", blob))
