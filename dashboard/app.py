# dashboard/app.py  (VERSION 3.7)
# Live public results dashboard for the national and provincial ballots. Everything on it is rebuilt from the
# public records of the voting contract on the blockchain (chain.py), except the moderated protest comments.
import hashlib
import importlib
import inspect
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import chain
import comments
import contested
import fraud
import mapwidget
import report
import special
import tally
import ui
import votewindow

st.set_page_config(page_title="SA Live Election Results", page_icon="🗳️", layout="wide", initial_sidebar_state="collapsed")

# A dashboard that has been running for a while keeps old copies of these files in memory. Reloading them on every
# page run means a replaced file takes effect straight away, and the check below explains clearly if a file is outdated.
for _module in (ui, tally, comments, contested, fraud, special, votewindow, mapwidget, report):
    importlib.reload(_module)
if "fraud" not in inspect.signature(mapwidget.build_html).parameters:
    st.error("The file dashboard\\mapwidget.py is an OLD version. Copy the newest mapwidget.py from the latest zip into the "
             "dashboard folder (replace the old one), then restart the dashboard.")
    st.stop()

def get_setting(name, default=None):
    """Reads a setting from Streamlit secrets first, then from environment variables."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)


@st.cache_resource(show_spinner="Connecting to Ethereum Sepolia")
def get_ledger(rpc_url, contract_address, start_block, history_url):
    return chain.VoteLedger(rpc_url, contract_address, start_block, history_url)


@st.cache_data(ttl=30, show_spinner=False)
def get_comments(url, key):
    return comments.fetch_with_status(url, key)


@st.cache_data(ttl=30, show_spinner=False)
def get_fraud_counts(url, key):
    return fraud.fetch_counts(url, key)


@st.cache_data(ttl=30, show_spinner=False)
def get_disputes(url, key):
    return contested.fetch(url, key)


@st.cache_data(ttl=30, show_spinner=False)
def get_special_counts(url, key):
    return special.fetch_counts(url, key)


@st.cache_data(ttl=5, show_spinner=False)
def get_voting_status(url):
    return votewindow.fetch_status(url)


def local_stamp():
    """Date and time in South Africa to the minute (so the PDF is rebuilt at most once a minute)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Africa/Johannesburg")).strftime("%Y-%m-%d %H:%M SAST")
    except Exception:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


@st.cache_data(show_spinner=False, max_entries=6)
def make_pdf(fingerprint, _state, election_name, election_open, latest_block, contract, as_at):
    """Builds the PDF once per change in the numbers (or once a minute), not on every refresh."""
    return report.build_pdf(election_name, election_open, _state, as_at, latest_block, contract, "Ethereum Sepolia (test network)")


def show(markup):
    st.markdown(markup, unsafe_allow_html=True)


def safely(make, fallback):
    """The extras (voting hours, fraud and special-vote counts) must never take the whole dashboard down:
    if one of them fails, the dashboard keeps working without it and the reason is written to the app log."""
    try:
        return make()
    except Exception as exc:
        print(f"[dashboard] optional part failed and was skipped: {exc!r}", file=sys.stderr)
        return fallback


# ---------------------------------------------------------------- configuration

rpc_url = get_setting("RPC_URL", "https://ethereum-sepolia-rpc.publicnode.com")
contract_address = get_setting("CONTRACT_ADDRESS")
start_block = int(get_setting("DEPLOY_BLOCK", "0"))
explorer_url = get_setting("EXPLORER_URL", "https://sepolia.etherscan.io").rstrip("/")
# Where old records are read from (the free blockchain connections delete old records). Empty = not used.
history_url = get_setting("HISTORY_API_URL", chain.DEFAULT_HISTORY_URL)
supabase_url = get_setting("SUPABASE_URL")
supabase_key = get_setting("SUPABASE_ANON_KEY")
# How often the page re-reads the blockchain. Default 2 minutes; set REFRESH_SECONDS in the secrets to change it.
APP_VERSION = "3.7"
REFRESH_SECONDS = max(10, int(get_setting("REFRESH_SECONDS", "120")))
# The audit ledger lists ballot tokens and transactions, so it is hidden by default.
show_ledger = get_setting("SHOW_LEDGER", "false").strip().lower() == "true"

show(ui.css())

if not contract_address:
    st.error("CONTRACT_ADDRESS is not set. Add it to the Streamlit Secrets (or .streamlit/secrets.toml).")
    st.stop()

try:
    ledger = get_ledger(rpc_url, contract_address, start_block, history_url)
except Exception as exc:
    st.error(f"Could not connect to the blockchain: {exc}")
    st.stop()


# ---------------------------------------------------------------- live view

@st.fragment(run_every=REFRESH_SECONDS)
def live_view():
    try:
        latest_block = ledger.sync()
        live = ledger.live_values()
    except Exception as exc:
        st.error(f"Blockchain read failed (will retry automatically): {exc}")
        return

    slots = max(live["parties"], len(ui.PARTIES))
    state = tally.build(ledger.events, ledger.revotes, slots)

    # voting hours: the contract must be open AND the scheduled hours must allow voting
    contract_open = bool(live["open"])
    hours = safely(lambda: get_voting_status(supabase_url), None)
    is_open, is_final = safely(lambda: votewindow.effective(live["open"], hours), (contract_open, not contract_open))
    fraud_rows, fraud_status = safely(lambda: get_fraud_counts(supabase_url, supabase_key), ([], "unreachable"))
    fraud_info = safely(lambda: fraud.summarise(fraud_rows, fraud_status), {"ok": False})

    # top: voters, the open/closed light with its countdown, then the headline numbers
    special_rows, special_status = safely(lambda: get_special_counts(supabase_url, supabase_key), ([], "unreachable"))
    special_info = safely(lambda: special.summarise(special_rows, special_status), {"ok": False})
    count_text, warn_message, state_text, sub_text = safely(
        lambda: votewindow.describe(hours, contract_open),
        ("", None, "VOTING OPEN" if contract_open else "VOTING CLOSED", "LIVE RESULTS" if contract_open else "VOTING CLOSED - FINAL RESULTS"))
    show(ui.banner(live["name"], state["voters"], is_open, is_final, count_text, warn_message, state_text, sub_text))
    by = state["by_ballot"]
    split = lambda key: f"Provincial {ui.fmt_int(by[0][key])} | National {ui.fmt_int(by[1][key])}"
    if fraud_info["ok"]:
        fraud_card = ("Attempted fraud", ui.fmt_int(fraud_info["total"]),
                      f"Deceased {ui.fmt_int(fraud_info['deceased'])} | Foreign national {ui.fmt_int(fraud_info['foreign'])}", "alert")
    else:
        fraud_card = ("Attempted fraud", "n/a", "Not available right now", "alert")
    special_card = ("Special votes", ui.fmt_int(special_info["total"]) if special_info["ok"] else "n/a",
                    "Voters, counted in the totals" if special_info["ok"] else "Not available right now")
    show(ui.kpis([
        ("Ballots counted", ui.fmt_int(state["ballots_counted"]), split("cast")),
        special_card,
        ("No vote (protest)", ui.fmt_int(state["protest"]), split("protest")),
        ("Spoilt ballots", ui.fmt_int(state["spoilt"]), split("spoilt")),
        fraud_card,
    ]))

    # a gap means the free connection deleted old records and the explorer could not fill them in
    if getattr(ledger, "gap", None):
        show(ui.status(False, f"The blockchain connection no longer keeps records before block {ui.fmt_int(ledger.gap[1])}, so ballots in blocks "
                              f"{ui.fmt_int(ledger.gap[0])} to {ui.fmt_int(ledger.gap[1] - 1)} may be missing below. The block explorer history could not be reached. "
                              "It retries automatically."))

    # integrity check: the contract counts every ballot itself, and we count the public records.
    # When it passes nothing is shown (hidden on purpose). A mismatch is still reported, because that needs attention.
    if len(ledger.events) != live["total"]:
        show(ui.status(False, f"The contract counted {ui.fmt_int(live['total'])} ballots but {ui.fmt_int(len(ledger.events))} records were read. "
                              "This is normal for a few seconds after a vote. If it stays, set DEPLOY_BLOCK to an earlier block."))

    # the interactive map, tables, seats and protest comments (comments sit under the map, and last on phones)
    comment_list, comment_status = safely(lambda: get_comments(supabase_url, supabase_key), ([], "unreachable"))
    ticker = safely(lambda: votewindow.ticker_script(supabase_url, contract_open), "")
    dispute_rows, dispute_status = safely(lambda: get_disputes(supabase_url, supabase_key), ([], "unreachable"))
    dispute_info = safely(lambda: contested.summarise(dispute_rows, dispute_status), {"ok": False, "items": []})
    components.html(mapwidget.build_html(state, slots, comment_list, comment_status, fraud_info, ticker,
                                         list(ledger.revotes), dispute_info), height=1000, scrolling=False)

    # then the PDF and the footer

    fingerprint = hashlib.sha1(json.dumps(tally.widget_payload(state), sort_keys=True).encode()).hexdigest()
    stamp = local_stamp()
    st.download_button("Download results (PDF)",
                       data=make_pdf(fingerprint, state, live["name"], bool(is_open), int(latest_block), contract_address, stamp),
                       file_name=f"election-results-{stamp[:10]}.pdf", mime="application/pdf", key="download_pdf")

    if show_ledger and ledger.events:
        with st.expander("Audit ledger (technical details)"):
            frame = pd.DataFrame(ledger.events[-30:][::-1])
            frame["Ballot"] = frame["ballot"].map({0: "Provincial", 1: "National"})
            frame["Choice"] = frame["choice"].map(lambda c: "Spoilt" if c == 254 else "No vote" if c == 255 else ui.party_list(slots)[c]["short"] if c < slots else str(c))
            frame["Municipality"] = frame["muni"].map(lambda m: tally.areas()["areas"][m]["n"])
            frame["Transaction"] = frame["tx"].map(lambda h: f"{explorer_url}/tx/{h}")
            st.dataframe(frame[["block", "Ballot", "Municipality", "Choice", "round", "Transaction"]].rename(columns={"block": "Block", "round": "Round"}),
                         hide_index=True, use_container_width=True,
                         column_config={"Transaction": st.column_config.LinkColumn("Transaction", display_text="View")})

    every = f"{REFRESH_SECONDS // 60} minute(s)" if REFRESH_SECONDS % 60 == 0 else f"{REFRESH_SECONDS} seconds"
    show(ui.footer(f"Last updated {local_stamp()}  |  Latest block {ui.fmt_int(latest_block)}  |  Refreshes every {every}  |  Dashboard {APP_VERSION}"))


live_view()
