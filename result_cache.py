"""Saves calculated results to disk so they survive restarts, and to a file the user can keep.

Results are only valid for the model that produced them, so the file carries torn_model.MODEL_VERSION and a
file from another version is ignored. Nothing here needs Streamlit.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import torn_model as tm

CACHE_PATH = Path(__file__).parent / ".result_cache.json"
MAX_ENTRIES = 3000


def to_text(store: dict) -> str:
    newest = dict(list(store.items())[-MAX_ENTRIES:])
    return json.dumps({"model_version": tm.MODEL_VERSION, "results": newest})


def from_text(text) -> dict:
    """Results from a saved file's text, or {} if it is damaged or from another model version."""
    try:
        data = json.loads(text)
        if data.get("model_version") != tm.MODEL_VERSION:
            return {}
        return {k: v for k, v in data["results"].items() if isinstance(v, dict) and "error" not in v}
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
