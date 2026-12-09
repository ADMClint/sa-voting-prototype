# dashboard/tally.py
# Turns the blockchain's VoteCast / RevoteOpened records into results, and works out seats.
# No Streamlit and no web3 in here, so it can be tested on its own.
import json
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"

PROVINCE_NAMES = ["Eastern Cape", "Free State", "Gauteng", "KwaZulu-Natal", "Limpopo",
                  "Mpumalanga", "North West", "Northern Cape", "Western Cape"]

# Number of seats in each provincial legislature (2024 determination by the IEC). Edit if it changes.
PROVINCIAL_SEATS = [72, 30, 80, 80, 64, 51, 38, 30, 42]
NATIONAL_SEATS = 400

BALLOT_PROVINCIAL = 0
BALLOT_NATIONAL = 1
CHOICE_SPOIL = 254
CHOICE_NO_VOTE = 255

_AREAS = None


def areas():
    """Static facts about the 213 municipalities (names, province, registered voters, outlines)."""
    global _AREAS
    if _AREAS is None:
        _AREAS = json.loads((ASSETS / "map.json").read_text(encoding="utf-8"))
    return _AREAS


# ----------------------------------------------------------------------------- seats

def droop_seats(votes, seats):
    """
    IEC method: quota = floor(valid votes / (seats + 1)) + 1. Each party gets floor(votes / quota)
    seats, and the seats still left go to the largest remainders (ties: the party with more votes).
    """
    total = sum(votes)
    if total <= 0 or seats <= 0:
        return [0] * len(votes)
    quota = total // (seats + 1) + 1
    won = [v // quota for v in votes]
    left = seats - sum(won)
    # Only parties that actually received votes can win a leftover seat.
    order = sorted((i for i in range(len(votes)) if votes[i] > 0), key=lambda i: (-(votes[i] % quota), -votes[i], i))
    for j in range(left):          # normally left < number of parties; cycling only covers lopsided edge cases
        won[order[j % len(order)]] += 1
    return won


# ----------------------------------------------------------------------------- tallies

def _empty(n):
    """One result row: votes for each party, then spoilt, then protest (no vote)."""
    return [0] * (n + 2)


def build(events, revotes, party_slots):
    """
    events:  dicts with ballot, province, muni, round, choice (one per VoteCast log)
    revotes: dicts with ballot, muni, new_round (one per RevoteOpened log)
    Only votes from an area's CURRENT round count; earlier rounds are reported as "set aside".
    Returns everything the map, tables, PDF and cards need.
    """
    n = party_slots
    a = areas()["areas"]
    muni_count = len(a)

    current = {}
    for r in revotes:
        key = (r["ballot"], r["muni"])
        current[key] = max(current.get(key, 1), r["new_round"])

    ballots = {}
    for b in (BALLOT_PROVINCIAL, BALLOT_NATIONAL):
        ballots[b] = {"muni": [_empty(n) for _ in range(muni_count)], "prov": [_empty(n) for _ in range(9)],
                      "nat": _empty(n), "set_aside": 0}

    for e in events:
        b, m, choice = e["ballot"], e["muni"], e["choice"]
        if b not in ballots or not 0 <= m < muni_count:
            continue
        if e["round"] != current.get((b, m), 1):
            ballots[b]["set_aside"] += 1
            continue
        slot = n if choice == CHOICE_SPOIL else n + 1 if choice == CHOICE_NO_VOTE else choice
        if not 0 <= slot < n + 2:
            continue
        p = a[m]["p"]
        ballots[b]["muni"][m][slot] += 1
        ballots[b]["prov"][p][slot] += 1
        ballots[b]["nat"][slot] += 1

    # seats: provincial legislatures from the provincial ballot, National Assembly from the national ballot
    seats_prov = [droop_seats(ballots[BALLOT_PROVINCIAL]["prov"][p][:n], PROVINCIAL_SEATS[p]) for p in range(9)]
    seats_nat = droop_seats(ballots[BALLOT_NATIONAL]["nat"][:n], NATIONAL_SEATS)

    cast = lambda row: sum(row)
    return {
        "party_slots": n,
        "ballots": ballots,
        "seats_prov": seats_prov,
        "seats_nat": seats_nat,
        "voters": max(cast(ballots[0]["nat"]), cast(ballots[1]["nat"])),
        "ballots_counted": cast(ballots[0]["nat"]) + cast(ballots[1]["nat"]),
        "protest": ballots[0]["nat"][n + 1] + ballots[1]["nat"][n + 1],
        "spoilt": ballots[0]["nat"][n] + ballots[1]["nat"][n],
        "set_aside": ballots[0]["set_aside"] + ballots[1]["set_aside"],
        # the same numbers per ballot, so the headline cards can show exactly how they add up
        "by_ballot": {b: {"cast": cast(ballots[b]["nat"]), "spoilt": ballots[b]["nat"][n], "protest": ballots[b]["nat"][n + 1]}
                      for b in (BALLOT_PROVINCIAL, BALLOT_NATIONAL)},
    }


def widget_payload(state, fraud=None, revotes=None, disputes=None):
    """Compact numbers for the browser map: arrays only, no geometry. `fraud` = fraud.summarise(...) or None."""
    out = {"slots": state["party_slots"], "seatsNat": state["seats_nat"], "seatsProv": state["seats_prov"],
           "provSeatTotals": PROVINCIAL_SEATS, "natSeatTotal": NATIONAL_SEATS, "ballots": {}}
    if fraud and fraud.get("ok"):
        out["fraud"] = {"ok": True, "total": fraud["by_province"], "deceased": fraud["deceased_by_province"],
                        "foreign": fraud["foreign_by_province"]}
    # Status board: re-votes that were opened on the blockchain, and the disputes the owner flagged
    out["revotes"] = [{"b": r.get("ballot"), "m": r.get("muni"), "r": r.get("new_round"), "blk": r.get("block")}
                      for r in (revotes or [])]
    out["disputes"] = {"ok": bool(disputes and disputes.get("ok")), "items": (disputes or {}).get("items", [])}
    for b in (0, 1):
        t = state["ballots"][b]
        out["ballots"][str(b)] = {"nat": t["nat"], "prov": t["prov"],
                                  "muni": [row if any(row) else 0 for row in t["muni"]], "setAside": t["set_aside"]}
    return out
