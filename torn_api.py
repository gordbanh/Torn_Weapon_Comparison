"""Read your own Item Market listings from the Torn API and turn Ranked War weapons into weapon forms.

Nothing here knows about Streamlit. The key is only ever sent to api.torn.com in a request header; it is
never stored, logged or put in an error message.

Ranked War weapons are recognised by their coloured rarity (yellow, orange or red): those are the weapons
that carry bonuses. Plain weapons (rarity null), armor, and every other item are ignored.
"""

from __future__ import annotations

from typing import Optional

import requests

import torn_model as tm
import weapon_bonuses as wb
from weapon_presets import MELEE_WEAPONS, WEAPON_PRESETS

API_ROOT = "https://api.torn.com"
LISTINGS_URL = API_ROOT + "/v2/user/itemmarket"
PAGE_SIZE = 100
MAX_PAGES = 20            # 2,000 listings; Torn allows 100 requests a minute per user
TIMEOUT_SECONDS = 20
RARITIES = ("yellow", "orange", "red")
FIREARM_TYPES = ("Primary", "Secondary")
MELEE_TYPE = "Melee"


class TornApiError(Exception):
    """A problem talking to Torn, worded so it can be shown to the user. Never contains the key."""


def _scrub(text: str, key: str) -> str:
    return text.replace(key, "***") if key else text


def _get(url: str, key: str, session) -> dict:
    if not url.startswith(API_ROOT + "/"):          # never send the key anywhere but Torn
        raise TornApiError("Torn returned an unexpected next-page address, so loading stopped.")
    try:
        response = session.get(url, headers={"Authorization": f"ApiKey {key}", "Accept": "application/json"},
                               timeout=TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        raise TornApiError("Could not reach the Torn API: " + _scrub(str(exc), key)) from None
    try:
        data = response.json()
    except ValueError:
        raise TornApiError(f"Torn answered with something that is not JSON (HTTP {response.status_code}).") from None
    error = data.get("error") if isinstance(data, dict) else None
    if error:
        code = error.get("code") if isinstance(error, dict) else None
        message = error.get("error") if isinstance(error, dict) else str(error)
        hint = {2: " Check that the key was copied in full.",
                16: " The key's access level is too low: use a Limited key.",
                5: " Too many requests, wait a minute and try again.",
                8: " Torn has temporarily blocked this connection, wait and try again."}.get(code, "")
        raise TornApiError(_scrub(f"Torn said: {message} (code {code}).{hint}", key))
    if response.status_code >= 400:
        raise TornApiError(f"Torn answered with HTTP {response.status_code}.")
    return data


def fetch_listings(key: str, session=None, max_pages: int = MAX_PAGES) -> list[dict]:
    """All of your active Item Market listings (every page), as Torn returns them."""
    key = (key or "").strip()
    if not key:
        raise TornApiError("Enter your Torn API key first.")
    session = session or requests.Session()
    url, listings = f"{LISTINGS_URL}?limit={PAGE_SIZE}&offset=0", []
    for _ in range(max_pages):
        data = _get(url, key, session)
        page = data.get("itemmarket") or []
        listings.extend(page)
        url = ((data.get("_metadata") or {}).get("links") or {}).get("next")
        if not page or not url:
            break
    return listings


def _stat(item: dict, name: str) -> Optional[float]:
    value = (item.get("stats") or {}).get(name)
    return float(value) if isinstance(value, (int, float)) else None


def ranked_war_weapons(listings: list[dict]) -> list[dict]:
    """Your Ranked War weapons from the raw listings, one dict per listing, cheapest first."""
    found = []
    for listing in listings:
        item = listing.get("item") or {}
        if item.get("type") not in FIREARM_TYPES + (MELEE_TYPE,):
            continue
        if (item.get("rarity") or "").lower() not in RARITIES:
            continue
        damage, accuracy = _stat(item, "damage"), _stat(item, "accuracy")
        if damage is None or accuracy is None:
            continue
        found.append({
            "listing_id": listing.get("id"),
            "name": item.get("name", "?"),
            "type": item["type"],
            "uid": item.get("uid"),
            "damage": damage,
            "accuracy": accuracy,
            "quality": _stat(item, "quality"),
            "rarity": item["rarity"].lower(),
            "bonuses": [{"title": b.get("title", ""), "value": b.get("value")}
                        for b in item.get("bonuses") or []],
            "price": listing.get("price"),
            "amount": listing.get("amount", 1),
        })
    return sorted(found, key=lambda w: (w["name"], w["price"] or 0))


def bonus_text(weapon: dict) -> str:
    return ", ".join(f"{b['title']} {b['value']:g}%" if isinstance(b["value"], (int, float)) and b["value"]
                     else b["title"] for b in weapon["bonuses"]) or "no bonuses"


def label(weapon: dict) -> str:
    price = f"${weapon['price']:,}" if isinstance(weapon.get("price"), int) else "no price"
    return (f"{weapon['name']}  |  {weapon['rarity']}  |  dmg {weapon['damage']:g}  acc {weapon['accuracy']:g}"
            f"  |  {bonus_text(weapon)}  |  {price}")


def to_record(weapon: dict) -> tuple[dict, list[str]]:
    """A weapon-form record for this listing, plus notes about anything that could not be carried over."""
    notes = []
    melee = weapon["type"] == MELEE_TYPE
    weapon_type = tm.MELEE if melee else tm.FIREARM
    names = MELEE_WEAPONS if melee else WEAPON_PRESETS
    base = next((n for n in names if n.lower() == weapon["name"].lower()), None)
    if base is None:
        notes.append(f"{weapon['name']} is not in the Base weapon list, so the Base weapon was left empty.")
    record = {
        "weapon_type": weapon_type, "base_weapon": base, "name": "",
        "weapon_damage": weapon["damage"], "weapon_accuracy": weapon["accuracy"],
        "bonus_1": None, "bonus_1_pct": None, "bonus_2": None, "bonus_2_pct": None,
        "rate_of_fire_min": None, "rate_of_fire_max": None, "clip_size": None,
    }
    if base and not melee:
        record["rate_of_fire_min"], record["rate_of_fire_max"], record["clip_size"] = WEAPON_PRESETS[base][:3]
    elif not melee:
        notes.append("Rate of fire and clip size need filling in by hand.")
    slot = 1
    for bonus in weapon["bonuses"]:
        known = wb.lookup(bonus["title"])
        if known is None or not wb.is_calculated(known):
            notes.append(f"{bonus['title']} is not part of the calculation yet, so it was left out.")
        elif known.name in ("Rage", "Fury") and not melee:
            notes.append(f"{known.name} only works on melee weapons, so it was left out.")
        elif slot > 2:
            notes.append(f"Only two bonuses fit the form, so {known.name} was left out.")
        else:
            record[f"bonus_{slot}"], record[f"bonus_{slot}_pct"] = known.name, bonus["value"]
            slot += 1
    return record, notes
