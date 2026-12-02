# dashboard/comments.py
# Fetches the protest comments from Supabase. It can only ever see rows with status "approved" (the server marks
# comments that look like personal details as "rejected"), and only their province (the view hides the municipality).
import sys

import requests


def fetch_with_status(supabase_url, anon_key, limit=30):
    """
    Returns (comments, status).
      "ok"             comments were read (the list may be empty)
      "not_configured" SUPABASE_URL / SUPABASE_ANON_KEY are not set in the dashboard settings
      "key_rejected"   Supabase refused the key (wrong key, or the secret key was used)
      "not_found"      the approved_comments view does not exist in the database
      "unreachable"    anything else (no internet, Supabase down)
    The exact answer is also printed in the terminal where the dashboard runs, to help fix problems.
    """
    if not supabase_url or not anon_key:
        return [], "not_configured"
    try:
        response = requests.get(
            f"{supabase_url.rstrip('/')}/rest/v1/approved_comments",
            params={"select": "id,ballot_type,province,comment,created_at", "order": "created_at.desc", "limit": str(limit)},
            headers={"apikey": anon_key},
            timeout=8,
        )
        code = getattr(response, "status_code", 200)
        if code in (401, 403):
            print(f"[comments] Supabase answered {code}: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "key_rejected"
        if code == 404:
            print(f"[comments] Supabase answered 404: {str(getattr(response, 'text', ''))[:200]}", file=sys.stderr)
            return [], "not_found"
        response.raise_for_status()
        return response.json(), "ok"
    except Exception as exc:
        print(f"[comments] could not read comments: {exc}", file=sys.stderr)
        return [], "unreachable"


def fetch_approved(supabase_url, anon_key, limit=30):
    """Older helper: the list of comments, or None when they cannot be read."""
    items, status = fetch_with_status(supabase_url, anon_key, limit)
    return items if status == "ok" else None
