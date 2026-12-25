"""Saved presets and the calculation history, kept in a local file and (optionally) in Supabase.

Everything is a small JSON document filed under a *kind* ("history", "attacker_preset", "defender_preset") and
an id. A local file (`.app_data.json`, git-ignored) always works; when a Supabase connection is given, every
change is also written to the `torn_store` table (see supabase_setup.sql) and loaded back on start, so the data
survives Streamlit Community Cloud rebuilds. Nothing here needs Streamlit.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import requests

LOCAL_PATH = Path(__file__).parent / ".app_data.json"
TABLE = "torn_store"
KINDS = ("history", "attacker_preset", "defender_preset")
MAX_HISTORY = 5000
TIMEOUT = 10
PAGE = 1000


class StoreRemote:
    """Supabase REST (PostgREST) access to the `torn_store` table."""

    def __init__(self, url: str, key: str):
        self.base = url.rstrip("/") + f"/rest/v1/{TABLE}"
        self.headers = {"apikey": key, "Content-Type": "application/json"}

    def load(self, kind: str) -> dict:
        found, start = {}, 0
        while True:
            reply = requests.get(
                self.base, headers={**self.headers, "Range": f"{start}-{start + PAGE - 1}"},
                params={"select": "item_id,data", "kind": f"eq.{kind}"}, timeout=TIMEOUT)
            reply.raise_for_status()
            rows = reply.json()
            found.update({row["item_id"]: row["data"] for row in rows})
            if len(rows) < PAGE:
                return found
            start += PAGE

    def put(self, kind: str, items: dict) -> None:
        rows = [{"kind": kind, "item_id": item_id, "data": data}
                for item_id, data in items.items()]
        for start in range(0, len(rows), 200):
            reply = requests.post(
                self.base, headers={**self.headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
                params={"on_conflict": "kind,item_id"}, data=json.dumps(rows[start:start + 200]), timeout=TIMEOUT)
            reply.raise_for_status()

    def delete(self, kind: str, item_ids: list) -> None:
        for item_id in item_ids:
            reply = requests.delete(self.base, headers=self.headers,
                                    params={"kind": f"eq.{kind}", "item_id": f"eq.{item_id}"}, timeout=TIMEOUT)
            reply.raise_for_status()


class AppData:
    def __init__(self, path: Path = LOCAL_PATH, remote: StoreRemote | None = None):
        self.path = path
        self.remote = remote
        self.status = "not set up" if remote is None else "not synced yet"
        self.data = {kind: {} for kind in KINDS}
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
            for kind in KINDS:
                if isinstance(stored.get(kind), dict):
                    self.data[kind] = stored[kind]
        except (OSError, ValueError, AttributeError):
            pass

    # -- reading -------------------------------------------------------------------------------
    def get(self, kind: str) -> dict:
        return self.data[kind]

    def sync(self) -> None:
        """Merge what the database holds into the local copy (done once when the app starts), then push back
        anything only the local copy has."""
        if self.remote is None:
            return
        try:
            for kind in KINDS:
                remote_items = self.remote.load(kind)
                local_only = {k: v for k, v in self.data[kind].items() if k not in remote_items}
                self.data[kind].update(remote_items)
                if local_only:
                    self.remote.put(kind, local_only)
            self._write_local()
            self.status = "connected"
        except Exception as error:
            self.status = f"could not reach the database ({type(error).__name__})"

    # -- writing -------------------------------------------------------------------------------
    def put(self, kind: str, items: dict) -> None:
        self.data[kind].update(items)
        if kind == "history" and len(self.data[kind]) > MAX_HISTORY:
            newest = sorted(self.data[kind].items(), key=lambda kv: kv[1].get("created_at", ""))[-MAX_HISTORY:]
            self.data[kind] = dict(newest)
        self._write_local()
        self._remote(lambda: self.remote.put(kind, items))

    def delete(self, kind: str, item_ids: list) -> None:
        for item_id in item_ids:
            self.data[kind].pop(item_id, None)
        self._write_local()
        self._remote(lambda: self.remote.delete(kind, list(item_ids)))

    def _remote(self, action) -> None:
        if self.remote is None:
            return
        try:
            action()
            self.status = "connected"
        except Exception as error:
            self.status = f"could not save to the database ({type(error).__name__})"

    def _write_local(self) -> None:
        try:
            handle, name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(self.data, out)
            os.replace(name, self.path)
        except OSError:
            pass
