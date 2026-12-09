# dashboard/contested.py
# Areas the election owner has marked as CONTESTED (a formal dispute). The public database view only holds the municipality
# code, the ballot, a status and a short public note: nothing about any voter.
import sys

import requests


def fetch(supabase_url, anon_key):
    """Returns (rows, status). status: ok | not_configured | key_rejected | not_found | unreachable."""
    if not supabase_url or not anon_key:
        return [], "not_configured"
    try:
        response = requests.get(
            f"{supabase_url.rstrip('/')}/rest/v1/contested_public",
            params={"select": "municipality_code,ballot,status,note,created_at", "order": "created_at.desc", "limit": "50"},
            headers={"apikey": anon_key},
            timeout=8,
        )
        code = getattr(response, "status_code", 200)
        if code in (401, 403):
            print(f"[contested] Supabase answered {code}: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "key_rejected"
        if code == 404:
            print(f"[contested] Supabase answered 404: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "not_found"
        response.raise_for_status()
        return response.json(), "ok"
    except Exception as exc:
        print(f"[contested] could not read disputes: {exc}", file=sys.stderr)
        return [], "unreachable"


def summarise(rows, status="ok"):
    """{'ok': bool, 'items': [{code, ballot, status, note}]} ready for the Status board."""
    out = {"ok": status == "ok", "status": status, "items": []}
    if status != "ok":
        return out
    for row in rows or []:
        try:
            out["items"].append({
                "code": str(row.get("municipality_code", "")).strip(),
                "ballot": int(row.get("ballot", 2)),
                "status": str(row.get("status", "under_review")),
                "note": str(row.get("note") or "")[:300],
            })
        except (TypeError, ValueError):
            continue
    return out
