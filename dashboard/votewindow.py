# dashboard/votewindow.py
# Voting hours on the dashboard: reads the server's open/closed status and draws the live countdown strip.
# The strip is a small web page (plain HTML and JavaScript) shown in a frame under the banner. It asks the server for
# the status itself and ticks every second, so the countdown keeps moving between the dashboard's slower refreshes.
# When voting opens or closes it also switches the banner's green/red light, so nothing waits for the next refresh.
import json
import sys

import requests


def api_base(supabase_url):
    return f"{str(supabase_url).rstrip('/')}/functions/v1/voting-api" if supabase_url else ""


def fetch_status(supabase_url):
    """The public status dict from the server (state, nextChangeAt, warning, final ...) or None if it cannot be read."""
    if not supabase_url:
        return None
    try:
        response = requests.get(f"{api_base(supabase_url)}/status", timeout=6)
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) and "state" in data else None
    except Exception as exc:
        print(f"[votewindow] could not read the voting status: {exc}", file=sys.stderr)
        return None


def effective(contract_open, status):
    """(open, final): the contract must be open AND the voting hours must allow it."""
    window_open = True if status is None else status.get("state") == "open"
    is_open = bool(contract_open) and window_open
    final = (not contract_open) or bool(status and status.get("final"))
    return is_open, final


_PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
html,body{margin:0;background:transparent;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
#strip{margin:10px 0 0;border-radius:10px;padding:10px 14px;text-align:center;color:#fff;background:#64748B}
#strip b{display:block;font-size:.95rem;letter-spacing:.06em}
#strip span{display:block;font-size:.95rem;font-weight:600;margin-top:2px}
.open{background:#2E7D32}.closing{background:#C62828}.closed{background:#334155}.opening{background:#F9A825;color:#1F2937}
@media (prefers-reduced-motion:no-preference){.closing{animation:pulse 1.4s infinite}}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.78}}
</style></head><body><div id="strip" role="status"><b>Checking the voting hours</b></div>
<script>
const API = __API__, CONTRACT_OPEN = __OPEN__;
let snap = null, loading = false;
const two = n => String(n).padStart(2, "0");
function clock(total) { const s = Math.max(0, Math.floor(total)), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  return d > 0 ? `${d}d ${two(h)}:${two(m)}:${two(x)}` : h > 0 ? `${h}:${two(m)}:${two(x)}` : `${two(m)}:${two(x)}`; }
async function load() { if (!API || loading) return; loading = true;
  try { const t0 = Date.now(), r = await fetch(API + "/status", {cache: "no-store"}); if (!r.ok) throw 0; const d = await r.json(), t1 = Date.now();
    snap = {d, offset: d.serverTime - Math.round((t0 + t1) / 2)}; } catch (e) { /* keep the last known status */ } finally { loading = false; } }
function syncBanner(open, final) { try { const doc = window.parent.document;
  doc.querySelectorAll('[data-live="dot"]').forEach(el => { el.classList.toggle("on", open); el.classList.toggle("off", !open); });
  const st = doc.querySelector('[data-live="state"]'); if (st) st.textContent = open ? "VOTING OPEN" : "VOTING CLOSED";
  const sub = doc.querySelector('[data-live="sub"]'); if (sub) sub.textContent = open ? "LIVE RESULTS" : (final ? "VOTING CLOSED - FINAL RESULTS" : "VOTING CLOSED - RESULTS SO FAR");
 } catch (e) { /* the banner sits outside this frame; if it cannot be reached, the next refresh fixes it */ } }
function fit() { try { const f = window.frameElement; if (!f) return; const h = Math.ceil(document.body.getBoundingClientRect().height) + 12; f.style.height = h + "px"; f.setAttribute("height", h + "px"); } catch (e) {} }
function draw() {
  const el = document.getElementById("strip"); let cls = "closed", title = "", text = "", flipped = false;
  if (!CONTRACT_OPEN) { title = "VOTING CLOSED"; text = "The election has been closed. Final results."; syncBanner(false, true); }
  else if (!snap) { cls = ""; title = "Checking the voting hours"; }
  else {
    const d = snap.d, now = Date.now() + snap.offset; let state = d.state, left = null, warn = null, next = d.nextChange;
    if (d.nextChangeAt !== null && d.nextChangeAt !== undefined) { const ms = d.nextChangeAt - now;
      if (ms <= 0) { state = d.state === "open" ? "closed" : "open"; next = null; flipped = true; }
      else { left = Math.ceil(ms / 1000); if (d.warnSeconds > 0 && ms <= d.warnSeconds * 1000) warn = d.state === "open" ? "closing" : "opening"; } }
    if (state === "open") { cls = warn === "closing" ? "closing" : "open";
      title = warn === "closing" ? "WARNING: VOTING IS ABOUT TO CLOSE" : "VOTING IS OPEN";
      text = left !== null ? (warn === "closing" ? `Voting closes in ${clock(left)}` : `Closes in ${clock(left)}`) : ""; }
    else { cls = warn === "opening" ? "opening" : "closed"; title = "VOTING IS CLOSED";
      text = d.final ? "Voting has ended. Final results." : warn === "opening" ? `Voting will be opened in ${clock(left)}. Please have your identity document ready.` : (left !== null && next === "opens" ? `Voting opens in ${clock(left)}` : ""); }
    syncBanner(state === "open", Boolean(d.final));
    if (flipped) load();
  }
  el.className = cls; el.innerHTML = `<b>${title}</b>` + (text ? `<span>${text}</span>` : ""); fit();
}
load().then(draw); setInterval(load, 20000); setInterval(draw, 1000); draw();
</script></body></html>"""


def strip_html(supabase_url, contract_open):
    """The countdown strip as one HTML string, for streamlit's components.html."""
    return _PAGE.replace("__API__", json.dumps(api_base(supabase_url))).replace("__OPEN__", "true" if contract_open else "false")
