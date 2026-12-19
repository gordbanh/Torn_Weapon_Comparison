"""Saves calculated results to disk so they survive restarts, and to a file the user can keep.

Results are only valid for the model that produced them, so the file carries torn_model.MODEL_VERSION and a
file from another version is ignored. Nothing here needs Streamlit.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import requests

import torn_model as tm

CACHE_PATH = Path(__file__).parent / ".result_cache.json"
MAX_ENTRIES = 3000


def digest(key: str) -> str:
    """Short fixed-size id for a calculation (a hash of its inputs and the model version)."""
    if len(key) == 64 and all(c in "0123456789abcdef" for c in key):
        return key
    return hashlib.sha256(f"{tm.MODEL_VERSION}|{key}".encode()).hexdigest()


def to_text(store: dict) -> str:
    newest = dict(list(store.items())[-MAX_ENTRIES:])
    return json.dumps({"model_version": tm.MODEL_VERSION, "results": newest})


def from_text(text) -> dict:
    """Results from a saved file's text, or {} if it is damaged or from another model version."""
    try:
        data = json.loads(text)
        if data.get("model_version") != tm.MODEL_VERSION:
            return {}
        return {digest(k): v for k, v in data["results"].items() if isinstance(v, dict) and "error" not in v}
    except (ValueError, KeyError, AttributeError, TypeError):
        return {}


def load(path: Path = CACHE_PATH) -> dict:
    try:
        return from_text(path.read_text(encoding="utf-8"))
    except OSError:
        return {}


def save(store: dict, path: Path = CACHE_PATH) -> bool:
    """Write atomically; returns False (and carries on) if the folder is read-only."""
    try:
        handle, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as temp:
            temp.write(to_text(store))
        os.replace(temp_name, path)
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# Optional shared database (Supabase). Every call returns quietly with a message on failure, so the app keeps
# working from its local file if the database is unreachable.
# ---------------------------------------------------------------------------

TABLE = "torn_results"
TIMEOUT = 10
PAGE = 1000


class Remote:
    """Supabase REST (PostgREST) access to the `torn_results` table; see supabase_setup.sql."""

    def __init__(self, url: str, key: str):
        self.base = url.rstrip("/") + f"/rest/v1/{TABLE}"
        # New-style sb_secret_ keys go in the apikey header only (they are not JWTs).
        self.headers = {"apikey": key, "Content-Type": "application/json"}

    def load(self) -> dict:
        found, start = {}, 0
        while True:
            reply = requests.get(
                self.base, headers={**self.headers, "Range": f"{start}-{start + PAGE - 1}"},
                params={"select": "cache_key,result", "model_version": f"eq.{tm.MODEL_VERSION}"},
                timeout=TIMEOUT)
            reply.raise_for_status()
            rows = reply.json()
            found.update({row["cache_key"]: row["result"] for row in rows})
            if len(rows) < PAGE:
                return found
            start += PAGE

    def save(self, items: dict) -> None:
        rows = [{"cache_key": key, "model_version": tm.MODEL_VERSION, "result": value}
                for key, value in items.items()]
        for start in range(0, len(rows), 200):
            reply = requests.post(
                self.base, headers={**self.headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
                params={"on_conflict": "cache_key"}, data=json.dumps(rows[start:start + 200]), timeout=TIMEOUT)
            reply.raise_for_status()

    def clear(self) -> None:
        reply = requests.delete(self.base, headers=self.headers,
                                params={"model_version": f"eq.{tm.MODEL_VERSION}"}, timeout=TIMEOUT)
        reply.raise_for_status()
