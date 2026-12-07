# dashboard/special.py
# Special votes (cast on the special-votes day before election day). The public database view only holds COUNTS per province:
# nothing that identifies a voter or how anyone voted.
import sys

import requests


def fetch_counts(supabase_url, anon_key):
    """Returns (rows, status). status: ok | not_configured | key_rejected | not_found | unreachable."""
    if not supabase_url or not anon_key:
        return [], "not_configured"
    try:
        response = requests.get(
            f"{supabase_url.rstrip('/')}/rest/v1/special_counts_public",
            params={"select": "province,votes"},
            headers={"apikey": anon_key},
            timeout=8,
        )
        code = getattr(response, "status_code", 200)
        if code in (401, 403):
            print(f"[special] Supabase answered {code}: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "key_rejected"
        if code == 404:
            print(f"[special] Supabase answered 404: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "not_found"
        response.raise_for_status()
        return response.json(), "ok"
    except Exception as exc:
        print(f"[special] could not read special votes: {exc}", file=sys.stderr)
        return [], "unreachable"


def summarise(rows, status="ok"):
    out = {"ok": status == "ok", "status": status, "total": 0}
    if status != "ok":
        return out
    for row in rows or []:
        try:
            out["total"] += int(row.get("votes", 0))
        except (TypeError, ValueError):
            continue
    return out
