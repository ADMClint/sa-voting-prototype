# dashboard/app.py  (VERSION 2)
# Live public results dashboard for the national and provincial ballots. Everything on it is rebuilt from the
# public records of the voting contract on the blockchain (chain.py), except the moderated protest comments.
import hashlib
import json
import os
from datetime import datetime, timezone

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import chain
import comments
import mapwidget
import report
import tally
import ui

st.set_page_config(page_title="SA Live Election Results", page_icon="🗳️", layout="wide", initial_sidebar_state="collapsed")

REFRESH_SECONDS = 5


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
    return comments.fetch_approved(url, key)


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


# ---------------------------------------------------------------- configuration

rpc_url = get_setting("RPC_URL", "https://ethereum-sepolia-rpc.publicnode.com")
contract_address = get_setting("CONTRACT_ADDRESS")
start_block = int(get_setting("DEPLOY_BLOCK", "0"))
explorer_url = get_setting("EXPLORER_URL", "https://sepolia.etherscan.io").rstrip("/")
# Where old records are read from (the free blockchain connections delete old records). Empty = not used.
history_url = get_setting("HISTORY_API_URL", chain.DEFAULT_HISTORY_URL)
supabase_url = get_setting("SUPABASE_URL")
supabase_key = get_setting("SUPABASE_ANON_KEY")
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
        block_time = ledger.average_block_time(latest_block)
    except Exception as exc:
        st.error(f"Blockchain read failed (will retry automatically): {exc}")
        return

    slots = max(live["parties"], len(ui.PARTIES))
    state = tally.build(ledger.events, ledger.revotes, slots)

    show(ui.banner(live["name"], state["voters"], live["open"]))
    show(ui.kpis([
        ("Voters", ui.fmt_int(state["voters"])),
        ("Ballots counted", ui.fmt_int(state["ballots_counted"])),
        ("No vote (protest)", ui.fmt_int(state["protest"])),
        ("Spoilt ballots", ui.fmt_int(state["spoilt"])),
        ("Avg block time", f"{block_time:.1f} s"),
        ("Election status", "OPEN" if live["open"] else "CLOSED"),
    ]))

    # a gap means the free connection deleted old records and the explorer could not fill them in
    if getattr(ledger, "gap", None):
        show(ui.status(False, f"The blockchain connection no longer keeps records before block {ui.fmt_int(ledger.gap[1])}, so ballots in blocks "
                              f"{ui.fmt_int(ledger.gap[0])} to {ui.fmt_int(ledger.gap[1] - 1)} may be missing below. The block explorer history could not be reached. "
                              "It retries automatically."))

    # integrity check: the contract counts every ballot itself, and we count the public records
    if len(ledger.events) == live["total"]:
        show(ui.status(True, f"Integrity check passed: {ui.fmt_int(len(ledger.events))} public vote records match the contract's own ballot counter."))
    else:
        show(ui.status(False, f"The contract counted {ui.fmt_int(live['total'])} ballots but {ui.fmt_int(len(ledger.events))} records were read. "
                              "This is normal for a few seconds after a vote. If it stays, set DEPLOY_BLOCK to an earlier block."))

    # downloadable PDF
    fingerprint = hashlib.sha1(json.dumps(tally.widget_payload(state), sort_keys=True).encode()).hexdigest()
    stamp = local_stamp()
    st.download_button("Download results (PDF)",
                       data=make_pdf(fingerprint, state, live["name"], bool(live["open"]), int(latest_block), contract_address, stamp),
                       file_name=f"election-results-{stamp[:10]}.pdf", mime="application/pdf", key="download_pdf")

    # the interactive map, tables and seats
    components.html(mapwidget.build_html(state, slots), height=1000, scrolling=False)

    # protest comments (moderated)
    show(ui.ticker(get_comments(supabase_url, supabase_key) or []))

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

    show(ui.footer(f"Last updated {local_stamp()}  |  Latest block {ui.fmt_int(latest_block)}  |  Refreshes every {REFRESH_SECONDS} seconds"))


live_view()
