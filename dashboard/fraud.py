# dashboard/fraud.py
# Counts of attempted fraud (a deceased or foreign-national ID presented at a voting station), per province.
# The public database view only holds COUNTS (province and category). Names, ID numbers, photos and addresses never leave
# the private tables, so the dashboard cannot show them even by mistake.
import sys

import requests

import tally


def fetch_counts(supabase_url, anon_key):
    """Returns (rows, status). status: ok | not_configured | key_rejected | not_found | unreachable."""
    if not supabase_url or not anon_key:
        return [], "not_configured"
    try:
        response = requests.get(
            f"{supabase_url.rstrip('/')}/rest/v1/fraud_counts_public",
            params={"select": "province,category,attempts"},
            headers={"apikey": anon_key},
            timeout=8,
        )
        code = getattr(response, "status_code", 200)
        if code in (401, 403):
            print(f"[fraud] Supabase answered {code}: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "key_rejected"
        if code == 404:
            print(f"[fraud] Supabase answered 404: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "not_found"
        response.raise_for_status()
        return response.json(), "ok"
    except Exception as exc:
        print(f"[fraud] could not read fraud counts: {exc}", file=sys.stderr)
        return [], "unreachable"


def summarise(rows, status="ok"):
    """Turns the rows into per-province totals (same province order as the map)."""
    out = {"ok": status == "ok", "status": status, "total": 0, "deceased": 0, "foreign": 0,
           "by_province": [0] * 9, "deceased_by_province": [0] * 9, "foreign_by_province": [0] * 9}
    if status != "ok":
        return out
    for row in rows or []:
        try:
            index = tally.PROVINCE_NAMES.index(str(row.get("province")))
            count = int(row.get("attempts", 0))
        except (ValueError, TypeError):
            continue
        out["by_province"][index] += count
        out["total"] += count
        if row.get("category") == "deceased":
            out["deceased_by_province"][index] += count
            out["deceased"] += count
        elif row.get("category") == "foreign_national":
            out["foreign_by_province"][index] += count
            out["foreign"] += count
    return out
