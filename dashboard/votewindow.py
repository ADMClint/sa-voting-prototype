# dashboard/votewindow.py
# Voting hours on the dashboard: reads the server's open/closed status for the banner's green/red light and countdown.
# There is NO extra bar: the countdown sits inside the existing "VOTING OPEN / VOTING CLOSED" pill in the blue banner.
# A small script (it rides inside the map frame) asks the server for the status itself and ticks every second, so the
# countdown keeps moving between the dashboard's slower refreshes. When voting opens or closes it switches the banner's
# flashing light (green to red) and the words by itself, so nothing waits for the next refresh.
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


def _clock(total):
    s = max(0, int(total))
    d, h, m, x = s // 86400, s % 86400 // 3600, s % 3600 // 60, s % 60
    if d > 0:
        return f"{d}d {h:02d}:{m:02d}:{x:02d}"
    if h > 0:
        return f"{h}:{m:02d}:{x:02d}"
    return f"{m:02d}:{x:02d}"


def describe(status, contract_open=True):
    """(count_text, warn) for the banner, worked out the same way as the script below.
    count_text: the short line under the pill ("Closes in 12:00", "Opens in 25:00").
    warn: None, or (kind, sentence_one, sentence_two) for the full-width message in the last minutes before a change.
    kind is "closing" (red) or "opening" (amber)."""
    if not contract_open or not status:
        return "", None
    left = None
    nxt = status.get("nextChangeAt")
    if nxt is not None:
        left = max(0, (nxt - status.get("serverTime", nxt)) / 1000.0)
    warn = left is not None and status.get("warnSeconds", 0) > 0 and left <= status["warnSeconds"]
    if status.get("state") == "open":
        if left is None:
            return "", None
        text = f"Closes in {_clock(left)}"
        if warn:
            return text, ("closing", f"Voting is about to close in {_clock(left)}.", "Please finish your vote.")
        return text, None
    if status.get("final"):
        return "Voting has ended", None
    if left is None:
        return "", None
    text = f"Opens in {_clock(left)}"
    if warn:
        return text, ("opening", f"Voting will be opened in {_clock(left)}.", "Please have your identity document ready.")
    return text, None


_SCRIPT = r"""
(function () {
const API = __API__, CONTRACT_OPEN = __OPEN__;
let snap = null, loading = false;
const two = n => String(n).padStart(2, "0");
function clock(total) { const s = Math.max(0, Math.floor(total)), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  return d > 0 ? `${d}d ${two(h)}:${two(m)}:${two(x)}` : h > 0 ? `${h}:${two(m)}:${two(x)}` : `${two(m)}:${two(x)}`; }
async function load() { if (!API || loading) return; loading = true;
  try { const t0 = Date.now(), r = await fetch(API + "/status", {cache: "no-store"}); if (!r.ok) throw 0; const d = await r.json(), t1 = Date.now();
    if (d && d.state) snap = {d, offset: d.serverTime - Math.round((t0 + t1) / 2)}; } catch (e) { /* keep the last known status */ } finally { loading = false; } }
// IMPORTANT: Streamlit's page engine owns the banner. We may only change attributes and the TEXT inside the existing pieces.
// Never add, remove or replace elements here: that makes Streamlit crash with "removeChild" the next time it refreshes.
const ZW = "\u200b";
function setText(el, t) { if (!el) return; const n = el.firstChild; if (n && n.nodeType === 3) { if (n.nodeValue !== t) n.nodeValue = t; } }
function setClass(el, c) { if (el && el.className !== c) el.className = c; }
function paint(open, final, count, warn) { try { const doc = window.parent.document;
  doc.querySelectorAll('[data-live="dot"]').forEach(el => { el.classList.toggle("on", open); el.classList.toggle("off", !open); });
  setText(doc.querySelector('[data-live="state"]'), open ? "VOTING OPEN" : "VOTING CLOSED");
  setText(doc.querySelector('[data-live="sub"]'), open ? "LIVE RESULTS" : "VOTING CLOSED - FINAL RESULTS");
  setText(doc.querySelector('[data-live="count"]'), count || ZW);
  setClass(doc.querySelector('[data-live="warn"]'), "iec-warn" + (warn ? " " + warn.kind : ""));
  setText(doc.querySelector('[data-live="w1"]'), warn ? warn.one : ZW);
  setText(doc.querySelector('[data-live="w2"]'), warn ? warn.two : ZW);
 } catch (e) { /* the banner sits outside this frame; if it cannot be reached, the next refresh fixes it */ } }
function draw() {
  if (!CONTRACT_OPEN) { paint(false, true, "", null); return; }
  if (!snap) return;
  const d = snap.d, now = Date.now() + snap.offset; let state = d.state, left = null, warn = false, next = d.nextChange, flipped = false;
  if (d.nextChangeAt !== null && d.nextChangeAt !== undefined) { const ms = d.nextChangeAt - now;
    if (ms <= 0) { state = d.state === "open" ? "closed" : "open"; next = null; flipped = true; }
    else { left = Math.ceil(ms / 1000); warn = d.warnSeconds > 0 && ms <= d.warnSeconds * 1000; } }
  let count = "", w = null;
  if (state === "open") { if (left !== null) { count = `Closes in ${clock(left)}`; if (warn) w = {kind: "closing", one: `Voting is about to close in ${clock(left)}.`, two: "Please finish your vote."}; } }
  else if (d.final) { count = "Voting has ended"; }
  else if (left !== null && next === "opens") { count = `Opens in ${clock(left)}`; if (warn) w = {kind: "opening", one: `Voting will be opened in ${clock(left)}.`, two: "Please have your identity document ready."}; }
  paint(state === "open", Boolean(d.final), count, w);
  if (flipped) load();
}
load().then(draw); setInterval(load, 20000); setInterval(draw, 1000);
})();
"""


def ticker_script(supabase_url, contract_open):
    """JavaScript (no page, no visible bar) that keeps the banner's light, words and countdown live."""
    if not supabase_url:
        return ""
    return _SCRIPT.replace("__API__", json.dumps(api_base(supabase_url))).replace("__OPEN__", "true" if contract_open else "false")
