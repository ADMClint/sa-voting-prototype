# dashboard/ui.py
# Look and feel of the results dashboard (page styling, banner, cards, comment ticker).
# No Streamlit in here, so it can be tested on its own.
import base64
import html
from pathlib import Path

# Sampled from the IEC logo's blue. To match the IEC website banner exactly, colour-pick it and edit these.
IEC_BLUE = "#0078C4"
IEC_BLUE_DARK = "#005A96"

LOGO_DIR = Path(__file__).parent / "assets" / "logos"

# The party NUMBER is what the blockchain stores. It must match voter-app/src/parties.js.
# To add a party: append it here and in parties.js with the next number, add its logo file, and raise the
# contract's party count (setPartyCount). Never renumber existing parties. Colours are arbitrary demo colours.
PARTIES = [
    {"id": 0, "short": "ActionSA", "name": "ActionSA", "color": "#26A69A", "logo": "actionsa"},
    {"id": 1, "short": "ACDP", "name": "African Christian Democratic Party", "color": "#7E57C2", "logo": "acdp"},
    {"id": 2, "short": "ANC", "name": "African National Congress", "color": "#2E9E4F", "logo": "anc"},
    {"id": 3, "short": "ATM", "name": "African Transformation Movement", "color": "#A1887F", "logo": "atm"},
    {"id": 4, "short": "AMM", "name": "Afrika Mayibuye Movement", "color": "#EC407A", "logo": "amm"},
    {"id": 5, "short": "DA", "name": "Democratic Alliance", "color": "#1E6FD9", "logo": "da"},
    {"id": 6, "short": "EFF", "name": "Economic Freedom Fighters", "color": "#E53935", "logo": "eff"},
    {"id": 7, "short": "IFP", "name": "Inkatha Freedom Party", "color": "#FBC02D", "logo": "ifp"},
    {"id": 8, "short": "LPSA", "name": "Labour Party of South Africa", "color": "#9CCC65", "logo": "lpsa"},
    {"id": 9, "short": "OHM", "name": "Organic Humanity Movement", "color": "#263238", "logo": "ohm"},
    {"id": 10, "short": "PAC", "name": "Pan Africanist Congress of Azania", "color": "#00838F", "logo": "pac"},
    {"id": 11, "short": "PA", "name": "Patriotic Alliance", "color": "#FB8C00", "logo": "pa"},
    {"id": 12, "short": "SACP", "name": "South African Communist Party", "color": "#8E0000", "logo": "sacp"},
    {"id": 13, "short": "MK", "name": "uMkhonto weSizwe Party", "color": "#5D4037", "logo": "mk"},
    {"id": 14, "short": "FF Plus", "name": "Freedom Front Plus", "color": "#FF7043", "logo": "ffplus"},
]


def party_list(slots):
    """The parties for `slots` party numbers, with a plain placeholder for any number we have no details for."""
    out = []
    for i in range(slots):
        out.append(PARTIES[i] if i < len(PARTIES) else
                   {"id": i, "short": f"Party {i}", "name": f"Party {i}", "color": "#64748B", "logo": None})
    return out


_logo_cache = {}


def logo_uri(key):
    if key is None:
        return None
    if key not in _logo_cache:
        path = LOGO_DIR / f"{key}.png"
        _logo_cache[key] = ("data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")) if path.exists() else None
    return _logo_cache[key]


def logo_css():
    """One CSS class per logo (.lg-anc, .lg-da, ...). Sent once, so refreshes stay small."""
    keys = [p["logo"] for p in PARTIES] + ["iec"]
    return "\n".join(f'.lg-{k} {{background-image: url("{logo_uri(k)}");}}' for k in keys if logo_uri(k))


def _one_line(markup):
    return "".join(line.strip() for line in markup.strip().splitlines())


def fmt_int(value):
    """South African style thousands separator: 1 234 567."""
    return f"{int(value):,}".replace(",", " ")


_CSS = """
<style>
#MainMenu, footer, header[data-testid="stHeader"] {display: none !important;}
.stApp, [data-testid="stAppViewContainer"] {background: #EEF3F8; overflow-x: hidden;}
.block-container {padding-top: 0 !important; padding-bottom: 3rem; max-width: 1200px;}
.iec-banner {background: __BLUE__; color: #fff; width: 100vw; margin-left: calc(50% - 50vw);
  box-shadow: 0 3px 8px rgba(0,0,0,.25); border-bottom: 4px solid __DARK__;}
.iec-inner {max-width: 1200px; margin: 0 auto; padding: 14px 24px; display: flex; align-items: center;
  justify-content: space-between; gap: 18px; flex-wrap: wrap;}
.iec-left {display: flex; align-items: center; gap: 16px;}
.logo-tile {background: #fff; border-radius: 12px; padding: 6px; width: 76px; height: 76px; display: flex;
  align-items: center; justify-content: center; box-shadow: 0 2px 6px rgba(0,0,0,.25);}
.iec-img {display: inline-block; width: 100%; height: 100%; background-repeat: no-repeat; background-position: center; background-size: contain;}
.iec-title {font-size: 1.7rem; line-height: 1.15; font-weight: 400;}
.iec-title b {font-weight: 800;}
.iec-sub {margin-top: 6px; font-size: .8rem; letter-spacing: .14em; font-weight: 700; display: flex; align-items: center; gap: 8px;}
.live-dot {width: 11px; height: 11px; border-radius: 50%; display: inline-block;}
.live-dot.on {background: #3DDC6B; color: #3DDC6B; animation: flicker 1.5s infinite;}
.live-dot.off {background: #FF3B30; color: #FF3B30; animation: flicker 1.1s infinite;}
@keyframes flicker {0%, 100% {opacity: 1; box-shadow: 0 0 9px 2px currentColor;}
  38% {opacity: .35; box-shadow: 0 0 2px 0 currentColor;} 46% {opacity: 1; box-shadow: 0 0 9px 2px currentColor;}
  68% {opacity: .55; box-shadow: 0 0 3px 0 currentColor;}}
@media (prefers-reduced-motion: reduce) {.live-dot.on, .live-dot.off {animation: none;}}
.iec-right {display: flex; flex-direction: column; align-items: flex-end; text-align: right; margin-left: auto;}
.iec-right .big {font-size: 2.6rem; font-weight: 800; line-height: 1;}
.iec-right .small {font-size: .75rem; letter-spacing: .14em; opacity: .9; margin-top: 4px;}
.iec-count {margin-top: 6px; font-size: .8rem; font-weight: 700; min-height: 1.3em;}
.iec-warn {display: none; box-sizing: border-box; flex: 0 0 100%; text-align: center; border-radius: 10px; padding: 8px 14px; font-weight: 700; font-size: .95rem;}
.iec-warn span {white-space: nowrap;}
.iec-warn.closing {display: block; background: #C62828; color: #fff; animation: softpulse 1.6s infinite;}
@keyframes softpulse {0%, 100% {opacity: 1;} 50% {opacity: .82;}}
.iec-warn.opening {display: block; background: #F9A825; color: #1F2937;}
@media (max-width: 700px) {.iec-warn span {display: block; white-space: normal;}}
@media (prefers-reduced-motion: reduce) {.iec-warn.closing {animation: none;}}
.iec-state {margin-top: 8px; display: flex; width: fit-content; align-items: center; gap: 8px; font-size: .78rem; font-weight: 800; letter-spacing: .12em; background: rgba(255,255,255,.16); border-radius: 999px; padding: 4px 12px;}
.notice {background: #FFF4CC; color: #6B5300; font-size: .82rem; padding: 7px 14px; text-align: center; border-radius: 0 0 8px 8px; margin-bottom: 4px;}
.kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin: 18px 0 12px;}
.kpi {background: #fff; border-radius: 10px; padding: 14px 18px; box-shadow: 0 1px 4px rgba(15,40,70,.12); border-top: 4px solid __BLUE__;}
.kpi .label {font-size: .72rem; letter-spacing: .08em; text-transform: uppercase; color: #5B6B7C; font-weight: 700;}
.kpi .value {font-size: 1.8rem; font-weight: 800; color: #0F2F4F; margin-top: 4px;}
.kpi .sub {font-size: .72rem; color: #5B6B7C; margin-top: 2px;}
.kpi.alert {border-top-color: #C62828;} .kpi.alert .value {color: #C62828;}
.status {border-radius: 8px; padding: 9px 14px; font-size: .88rem; margin-bottom: 14px;}
.status.ok {background: #E3F5E8; color: #14532D;}
.status.warn {background: #FFF1D6; color: #7A4A00;}
.panel {background: #fff; border-radius: 10px; padding: 16px 18px 14px; box-shadow: 0 1px 4px rgba(15,40,70,.12);}
.panel-h {font-size: 1.05rem; font-weight: 800; color: __BLUE__; border-bottom: 2px solid #E3EAF2; padding-bottom: 8px; margin-bottom: 8px;}
.panel-sub {font-size: .78rem; color: #6B7C8D; margin: 6px 0 0;}
.ticker {height: 170px; overflow: hidden; position: relative;}
.ticker-track {animation: scrollup var(--dur, 40s) linear infinite;}
.ticker:hover .ticker-track {animation-play-state: paused;}
@keyframes scrollup {from {transform: translateY(0);} to {transform: translateY(-50%);}}
@media (prefers-reduced-motion: reduce) {.ticker {overflow-y: auto;} .ticker-track {animation: none;}}
.cm {padding: 8px 0; border-bottom: 1px solid #EDF2F7;}
.cm-meta {display: block; font-size: .72rem; color: #6B7C8D; letter-spacing: .04em; text-transform: uppercase; margin-bottom: 2px;}
.cm-text {color: #0F2F4F; font-size: .95rem;}
.foot {text-align: center; color: #6B7C8D; font-size: .78rem; margin-top: 22px;}
@media (max-width: 800px) {.iec-title {font-size: 1.25rem;} .iec-right {text-align: left; align-items: flex-start; margin-left: 0;}}
</style>
"""


def css():
    """Page styling plus every logo as a CSS class. Rendered once, so refreshes stay small."""
    base = _CSS.replace("__BLUE__", IEC_BLUE).replace("__DARK__", IEC_BLUE_DARK)
    return _one_line(base.replace("</style>", logo_css() + "\n</style>"))


def banner(election_name, voters, election_open=True, final=True, count_text="", warn=None, state_text=None, sub_text=None):
    dot = "on" if election_open else "off"
    label = sub_text or ("LIVE RESULTS" if election_open else "VOTING CLOSED - FINAL RESULTS")
    # warn = None, or (kind, sentence_one, sentence_two) with kind "closing" or "opening": a full-width centred message row
    warn_class = f" {warn[0]}" if warn else ""
    # The two sentence spans and the count are ALWAYS present and always hold some text (an invisible zero-width space when
    # empty). The live script only changes the text inside them, never adds or removes anything, because Streamlit's page
    # engine owns these pieces and crashes ("removeChild") if they are removed behind its back.
    zw = "\u200b"
    one = html.escape(warn[1]) if warn else zw
    two = (html.escape(warn[2]) or zw) if warn else zw
    warn_html = f'<span data-live="w1">{one}</span> <span data-live="w2">{two}</span>'
    count_html = html.escape(count_text) if count_text else zw
    state = state_text or ("VOTING OPEN" if election_open else "VOTING CLOSED")
    return _one_line(f"""
<div class="iec-banner"><div class="iec-inner">
<div class="iec-left"><div class="logo-tile"><span class="iec-img lg-iec" role="img" aria-label="IEC logo"></span></div>
<div><div class="iec-title"><b>{html.escape(election_name)}</b> Results</div>
<div class="iec-sub"><span class="live-dot {dot}" data-live="dot"></span><span data-live="sub">{label}</span></div></div></div>
<div class="iec-right"><div class="big">{fmt_int(voters)}</div><div class="small">VOTERS</div>
<div class="iec-state"><span class="live-dot {dot}" data-live="dot"></span><span data-live="state">{state}</span></div>
<div class="iec-count" data-live="count">{count_html}</div></div>
<div class="iec-warn{warn_class}" data-live="warn">{warn_html}</div>
</div></div>
""")


def kpis(items):
    """items: (label, value) or (label, value, sub_text) or (label, value, sub_text, "alert") for a red card."""
    cards = []
    for item in items:
        label, value = item[0], item[1]
        sub = item[2] if len(item) > 2 and item[2] else ""
        tone = " alert" if len(item) > 3 and item[3] == "alert" else ""
        sub_html = f'<div class="sub">{html.escape(str(sub))}</div>' if sub else ""
        cards.append(f'<div class="kpi{tone}"><div class="label">{html.escape(label)}</div>'
                     f'<div class="value">{html.escape(str(value))}</div>{sub_html}</div>')
    return f'<div class="kpis">{"".join(cards)}</div>'


def status(ok, text):
    return f'<div class="status {"ok" if ok else "warn"}">{html.escape(text)}</div>'


def heading(text):
    return f'<div class="panel-h" style="margin-top:20px">{html.escape(text)}</div>'


def footer(text):
    # The "unofficial prototype" notice lives here now (small, but always on the page) instead of in a bar under the banner.
    note = "Unofficial prototype on a test blockchain. Not affiliated with, or endorsed by, the Electoral Commission of South Africa."
    return f'<div class="foot">{html.escape(text)}<br>{html.escape(note)}</div>'
