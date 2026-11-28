# dashboard/comments.py
# Fetches the moderated protest comments from Supabase. It can only ever see rows a moderator approved,
# and only their province (the database view hides the municipality).
import requests


def fetch_approved(supabase_url, anon_key, limit=30):
    """Returns a list of comments, or None when comments are not set up or cannot be reached."""
    if not supabase_url or not anon_key:
        return None
    try:
        response = requests.get(
            f"{supabase_url.rstrip('/')}/rest/v1/approved_comments",
            params={"select": "id,ballot_type,province,comment,created_at", "order": "created_at.desc", "limit": str(limit)},
            headers={"apikey": anon_key},
            timeout=8,
        )
        response.raise_for_status()
        return response.json()
    except Exception:
        return None
