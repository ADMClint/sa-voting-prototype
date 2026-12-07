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
    """Everything the banner shows about voting hours: (count_text, warn, state_text, sub_text).
    count_text: the short line under the pill ("Closes in 12:00", "Special votes open in 25:00").
    warn: None, or (kind, sentence_one, sentence_two) for the full-width message in the last minutes before a change;
          kind is "closing" (red) or "opening" (amber). This dashboard is public, so the closing warning is one sentence only.
    state_text: the words in the pill. sub_text: the line under the election title.
    The same rules are written again in JavaScript below (_SCRIPT): keep the two in step."""
    if not contract_open:
        return "", None, "VOTING CLOSED", "VOTING CLOSED - FINAL RESULTS"
    if not status:
        return "", None, "VOTING OPEN", "LIVE RESULTS"
    left = None
    nxt = status.get("nextChangeAt")
    if nxt is not None:
        left = max(0, (nxt - status.get("serverTime", nxt)) / 1000.0)
    warn = left is not None and status.get("warnSeconds", 0) > 0 and left <= status["warnSeconds"]
    if status.get("state") == "open":
        special = status.get("kind") == "special"
        sub = "LIVE RESULTS - SPECIAL VOTES" if special else "LIVE RESULTS"
        if left is None:
            return "", None, "VOTING OPEN", sub
        count = f"Special votes close in {_clock(left)}" if special else f"Closes in {_clock(left)}"
        return count, (("closing", f"Voting is about to close in {_clock(left)}.", "") if warn else None), "VOTING OPEN", sub
    if status.get("final") or (left is None and not status.get("started")):
        return ("Voting has ended" if status.get("final") else ""), None, "VOTING CLOSED", "VOTING CLOSED - FINAL RESULTS"
    if left is None:  # closed by hand, no planned opening
        return "", None, "VOTING CLOSED", "VOTING CLOSED - FINAL RESULTS"
    word = "VOTING PAUSED" if status.get("started") else "VOTING CLOSED"
    count = f"Special votes open in {_clock(left)}" if status.get("nextKind") == "special" else f"Opens in {_clock(left)}"
    message = ("opening", f"Voting will be opened in {_clock(left)}.", "Please have your identity document ready.") if warn else None
    return count, message, word, word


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
function paint(open, stateText, subText, count, warn) { try { const doc = window.parent.document;
  doc.querySelectorAll('[data-live="dot"]').forEach(el => { el.classList.toggle("on", open); el.classList.toggle("off", !open); });
  setText(doc.querySelector('[data-live="state"]'), stateText);
  setText(doc.querySelector('[data-live="sub"]'), subText);
  setText(doc.querySelector('[data-live="count"]'), count || ZW);
  setClass(doc.querySelector('[data-live="warn"]'), "iec-warn" + (warn ? " " + warn.kind : ""));
  setText(doc.querySelector('[data-live="w1"]'), warn ? warn.one : ZW);
  setText(doc.querySelector('[data-live="w2"]'), warn && warn.two ? warn.two : ZW);
 } catch (e) { /* the banner sits outside this frame; if it cannot be reached, the next refresh fixes it */ } }
function draw() {
  if (!CONTRACT_OPEN) { paint(false, "VOTING CLOSED", "VOTING CLOSED - FINAL RESULTS", "", null); return; }
  if (!snap) return;
  const d = snap.d, now = Date.now() + snap.offset; let state = d.state, left = null, warn = false, next = d.nextChange, flipped = false;
  if (d.nextChangeAt !== null && d.nextChangeAt !== undefined) { const ms = d.nextChangeAt - now;
    if (ms <= 0) { state = d.state === "open" ? "closed" : "open"; next = null; flipped = true; }
    else { left = Math.ceil(ms / 1000); warn = d.warnSeconds > 0 && ms <= d.warnSeconds * 1000; } }
  let count = "", w = null, stateText, subText;
  if (state === "open") {
    const special = d.state === "open" && d.kind === "special" && !flipped;
    stateText = "VOTING OPEN"; subText = special ? "LIVE RESULTS - SPECIAL VOTES" : "LIVE RESULTS";
    if (left !== null) { count = special ? `Special votes close in ${clock(left)}` : `Closes in ${clock(left)}`;
      if (warn) w = {kind: "closing", one: `Voting is about to close in ${clock(left)}.`, two: ""}; }
  } else if (d.final || (!flipped && left === null && !d.started)) { stateText = "VOTING CLOSED"; subText = "VOTING CLOSED - FINAL RESULTS"; if (d.final) count = "Voting has ended"; }
  else if (flipped || left !== null) {
    const word = (d.started || flipped) ? "VOTING PAUSED" : "VOTING CLOSED"; stateText = word; subText = word;
    if (left !== null) { count = d.nextKind === "special" ? `Special votes open in ${clock(left)}` : `Opens in ${clock(left)}`;
      if (warn) w = {kind: "opening", one: `Voting will be opened in ${clock(left)}.`, two: "Please have your identity document ready."}; }
  } else { stateText = "VOTING CLOSED"; subText = "VOTING CLOSED - FINAL RESULTS"; }
  paint(state === "open", stateText, subText, count, w);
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
