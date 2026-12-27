"""The Weapons section: one form per weapon.

Each weapon is a card: pick a Base weapon, enter Damage and Accuracy, then choose up to two bonuses from the
dropdowns and enter their %. The weapon name is filled in automatically (Base weapon + each bonus and its %) and
can be overwritten. When a bonus is chosen, its full row from the weapon bonus dictionary is shown for reference.

The data side (blank_record, parse_weapons, migrate_records, ...) is plain Python so it can be tested without
Streamlit; render_forms() draws the cards and keeps their values in st.session_state.
"""

from __future__ import annotations

import math

import pandas as pd
import streamlit as st

import torn_api
import torn_model as tm
import weapon_bonuses as wb
from weapon_presets import MELEE_WEAPONS, WEAPON_PRESETS

# Bonuses whose percent is a chance or share, so it cannot be above 100.
CHANCE_BONUSES = {"Bleed", "Puncture", "Penetrate", "Sure Shot", "Cripple", "Weaken", "Rage", "Fury",
                  "Deadly", "Double-edged", "Double Tap", "Motivation"}

# Bonuses that only work on melee weapons.
MELEE_ONLY_BONUSES = {"Rage", "Fury"}

# Bonuses that limit the weapon to a single clip (no reloads).
SINGLE_CLIP_BONUSES = {"Specialist"}

RECORD_KEYS = [
    "weapon_type", "base_weapon", "name", "weapon_damage", "weapon_accuracy",
    "bonus_1", "bonus_1_pct", "bonus_2", "bonus_2_pct",
    "rate_of_fire_min", "rate_of_fire_max", "clip_size",
]
INT_KEYS = ("rate_of_fire_min", "rate_of_fire_max", "clip_size")
FIELD_LABELS = {
    "weapon_damage": "Damage", "weapon_accuracy": "Accuracy",
    "rate_of_fire_min": "RoF min", "rate_of_fire_max": "RoF max", "clip_size": "Clip size",
}

# Settings files saved before the bonus dropdowns stored one column per bonus.
LEGACY_BONUS_COLUMNS = [
    ("bleed_proc_chance", "Bleed"), ("deadeye_damage_bonus", "Deadeye"), ("expose_crit_bonus", "Expose"),
    ("damage_bonus_pct", "Powerful"), ("puncture_chance", "Puncture"), ("penetrate_bonus_pct", "Penetrate"),
]


# ---------------------------------------------------------------------------
# Data helpers (no Streamlit)
# ---------------------------------------------------------------------------

def _clean(value):
    """NaN and empty strings become None."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def base_weapon_options(weapon_type) -> list[str]:
    return list(MELEE_WEAPONS) if weapon_type == tm.MELEE else list(WEAPON_PRESETS)


def blank_record() -> dict:
    record = {key: None for key in RECORD_KEYS}
    record["weapon_type"] = tm.FIREARM
    record["name"] = ""
    return record


def is_blank(record: dict) -> bool:
    """A card the user has not filled in (the automatic name does not count)."""
    return all(_clean(record.get(key)) is None for key in
               ("base_weapon", "weapon_damage", "weapon_accuracy", "bonus_1", "bonus_2"))


def automatic_name(record: dict) -> str:
    base = record.get("base_weapon") or ("Melee" if record.get("weapon_type") == tm.MELEE else None)
    return wb.auto_name(base, [(record.get("bonus_1"), record.get("bonus_1_pct")),
                               (record.get("bonus_2"), record.get("bonus_2_pct"))])


def bonus_problems(record: dict) -> list[str]:
    """Problems with the two bonus slots of one weapon (empty list when fine)."""
    problems, seen = [], []
    for slot in (1, 2):
        bonus = wb.lookup(_clean(record.get(f"bonus_{slot}")))
        if bonus is None:
            continue
        percent = _clean(record.get(f"bonus_{slot}_pct"))
        if bonus.name in seen:
            problems.append(f"{bonus.name} is chosen twice")
        seen.append(bonus.name)
        if percent is None:
            problems.append(f"Bonus {slot} ({bonus.name}) needs a % value")
        elif percent < 0:
            problems.append(f"Bonus {slot} ({bonus.name}) cannot be negative")
        elif bonus.name in CHANCE_BONUSES and percent > 100:
            problems.append(f"Bonus {slot} ({bonus.name}) is a chance, so it cannot be above 100%")
    return problems


def range_notes(record: dict) -> list[str]:
    """Soft warnings for a % outside the usual range in the dictionary (likely a typo)."""
    notes = []
    for slot in (1, 2):
        bonus = wb.lookup(_clean(record.get(f"bonus_{slot}")))
        percent = _clean(record.get(f"bonus_{slot}_pct"))
        if bonus is None or percent is None:
            continue
        usual = wb.usual_range(bonus)
        if usual and not (usual[0] <= percent <= usual[1]):
            notes.append(f"{percent:g}% is outside the usual {usual[0]:g}-{usual[1]:g}% range for {bonus.name}.")
    return notes


def parse_weapons(records: list[dict], with_records: bool = False):
    """Turn the forms into Weapon objects. Returns (weapons, errors); untouched cards are skipped.

    With with_records=True returns (weapons, errors, records) where records[i] is the form record of weapons[i]."""
    weapons, errors, seen, used = [], [], {}, []
    for index, record in enumerate(records):
        if is_blank(record):
            continue
        typed = _clean(record.get("name"))
        label = typed.strip() if isinstance(typed, str) else f"Weapon {index + 1}"
        weapon_type = record.get("weapon_type") if record.get("weapon_type") in tm.WEAPON_TYPES else tm.FIREARM
        melee = weapon_type == tm.MELEE

        required = ["weapon_damage", "weapon_accuracy"] + ([] if melee else ["rate_of_fire_min", "rate_of_fire_max", "clip_size"])
        missing = [FIELD_LABELS[key] for key in required if _clean(record.get(key)) is None]
        problems = bonus_problems(record)
        if missing:
            hint = " (choose a Base weapon to fill in the firing details)" if any(
                key in missing for key in ("RoF min", "RoF max", "Clip size")) else ""
            errors.append(f"{label}: fill in {', '.join(missing)}{hint}.")
        errors.extend(f"{label}: {problem}." for problem in problems)
        for slot in (1, 2):
            chosen_bonus = wb.lookup(_clean(record.get(f"bonus_{slot}")))
            if chosen_bonus and chosen_bonus.name in MELEE_ONLY_BONUSES and not melee:
                problems.append(f"{chosen_bonus.name} works on melee weapons only")
                errors.append(f"{label}: {chosen_bonus.name} works on melee weapons only (set Type to Melee).")
        if missing or problems:
            continue

        fields: dict[str, float] = {}
        for slot in (1, 2):
            bonus = wb.lookup(_clean(record.get(f"bonus_{slot}")))
            if bonus is not None:
                fields[bonus.field] = fields.get(bonus.field, 0.0) + float(record[f"bonus_{slot}_pct"])
                if bonus.name in SINGLE_CLIP_BONUSES and not melee:
                    fields["single_clip"] = True

        name = label
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            name = f"{name} ({seen[name]})"
        base = _clean(record.get("base_weapon"))
        if melee and base not in MELEE_WEAPONS:
            base = None            # a firearm name left over from before the type was switched
        # Melee ignores rate of fire and clip; keep the defaults so identical melee rows share a cached result.
        firing = {} if melee else {key: int(record[key]) for key in INT_KEYS}
        weapons.append(tm.Weapon(
            name=name, weapon_type=weapon_type, base_weapon=base,
            weapon_damage=float(record["weapon_damage"]), weapon_accuracy=float(record["weapon_accuracy"]),
            **firing, **fields))
        used.append(record)
    return (weapons, errors, used) if with_records else (weapons, errors)


def migrate_records(raw: list[dict]):
    """Turn saved weapons (new or older format) into form records. Returns (records, notes)."""
    records, notes = [], []
    for item in raw:
        record = blank_record()
        for key in RECORD_KEYS:
            if key in item:
                record[key] = _clean(item[key])
        record["name"] = record["name"] or ""
        if record["weapon_type"] not in tm.WEAPON_TYPES:
            record["weapon_type"] = tm.FIREARM
        if record["base_weapon"] not in base_weapon_options(record["weapon_type"]):
            record["base_weapon"] = None
        for key in INT_KEYS:
            if record[key] is not None:
                record[key] = int(record[key])
        for slot in (1, 2):
            bonus = wb.lookup(record[f"bonus_{slot}"])
            record[f"bonus_{slot}"] = bonus.name if bonus and wb.is_calculated(bonus) else None
        if "bonus_1" not in item and "bonus_2" not in item:        # older file: one column per bonus
            legacy = [(name, float(item[column])) for column, name in LEGACY_BONUS_COLUMNS
                      if _clean(item.get(column)) not in (None, 0)]
            for slot, (name, percent) in enumerate(legacy[:2], start=1):
                record[f"bonus_{slot}"], record[f"bonus_{slot}_pct"] = name, percent
            if len(legacy) > 2:
                dropped = ", ".join(f"{name} {percent:g}%" for name, percent in legacy[2:])
                notes.append(f"{record['name'] or 'A weapon'} had more than two bonuses; "
                             f"only the first two were kept (dropped {dropped}).")
        records.append(record)
    return records, notes


# ---------------------------------------------------------------------------
# Streamlit forms
# ---------------------------------------------------------------------------

def _key(row_id: int, field: str) -> str:
    return f"wf{row_id}_{field}"


def _store(row_id: int, record: dict) -> None:
    ss = st.session_state
    for field in RECORD_KEYS:
        ss[_key(row_id, field)] = record.get(field)
    # Mark the loaded name as customised unless it is the automatic one, and stop the base-weapon preset
    # from overwriting loaded firing details.
    ss[_key(row_id, "_auto")] = automatic_name(record)
    ss[_key(row_id, "_base_prev")] = record.get("base_weapon")
    ss[_key(row_id, "_type_prev")] = record.get("weapon_type")


# Set by the app: a function returning the saved history entries ({id: entry}), used by "Import from history".
history_source = None


def _history_choices() -> dict:
    """{label: entry} for the history dropdown, newest first."""
    entries = history_source() if history_source else {}
    ordered = sorted(entries.values(), key=lambda e: e.get("created_at", ""), reverse=True)[:500]
    choices = {}
    for entry in ordered:
        result = entry.get("result") or {}
        ttk = result.get("expected_turns_to_kill")
        label = (f"{entry.get('weapon_name', '?')}  |  {entry.get('weapon_type', '')}"
                 + (f"  |  TTK {ttk:.2f}" if ttk else "") + f"  |  {entry.get('created_at', '')[:10]}")
        while label in choices:
            label += " "
        choices[label] = entry
    return choices


def import_from_history(row_id: int, label: str | None) -> None:
    """Fill a weapon form with the specifications of a saved history entry (callback)."""
    entry = _history_choices().get(label) if label else None
    if entry is None or not entry.get("record"):
        return
    records, _notes = migrate_records([entry["record"]])
    _store(row_id, records[0])
    st.session_state.pop(_key(row_id, "history_pick"), None)


def _torn_choices() -> dict:
    """{label: weapon} for the Torn dropdown: the Ranked War listings loaded in the sidebar."""
    choices = {}
    for weapon in st.session_state.get("torn_listings") or []:
        text = torn_api.label(weapon)
        while text in choices:
            text += " "
        choices[text] = weapon
    return choices


def import_from_torn(row_id: int, text: str | None) -> None:
    """Fill a weapon form from a Torn Item Market listing (callback)."""
    weapon = _torn_choices().get(text) if text else None
    if weapon is None:
        return
    record, notes = torn_api.to_record(weapon)
    _store(row_id, record)
    st.session_state.pop(_key(row_id, "torn_pick"), None)
    if notes:
        st.toast("Imported, with notes: " + " ".join(notes), icon=":material/info:")


def _forget(row_id: int) -> None:
    prefix = f"wf{row_id}_"
    for key in [k for k in st.session_state if k.startswith(prefix)]:
        del st.session_state[key]


def load_records(records: list[dict]) -> None:
    """Replace all forms with these records."""
    for row_id in st.session_state.get("wf_ids", []):
        _forget(row_id)
    st.session_state["wf_ids"] = []
    for record in records:
        add_row(record)


def add_row(record: dict | None = None) -> None:
    ss = st.session_state
    row_id = ss.get("wf_next", 1)
    ss["wf_next"] = row_id + 1
    ss.setdefault("wf_ids", []).append(row_id)
    _store(row_id, record or blank_record())


def remove_row(row_id: int) -> None:
    st.session_state["wf_ids"].remove(row_id)
    _forget(row_id)


def duplicate_row(row_id: int) -> None:
    record = {field: st.session_state.get(_key(row_id, field)) for field in RECORD_KEYS}
    ids = st.session_state["wf_ids"]
    position = ids.index(row_id) + 1
    add_row(record)
    ids.insert(position, ids.pop())            # put the copy right after the original


def current_records() -> list[dict]:
    ss = st.session_state
    return [{field: _clean(ss.get(_key(row_id, field))) if field != "name" else (ss.get(_key(row_id, "name")) or "")
             for field in RECORD_KEYS} for row_id in ss.get("wf_ids", [])]


def _dictionary_frame(bonuses) -> pd.DataFrame:
    return pd.DataFrame([{
        "Effect": b.name, "Weapon Types": b.weapon_types, "Effect Type": b.effect_type,
        "Effect Description": b.description, "Full Range": b.full_range,
        "Yellow": b.yellow, "Orange": b.orange, "Red": b.red} for b in bonuses]).set_index("Effect")


def _type_legend(bonuses) -> str:
    codes = []
    for bonus in bonuses:
        for code in (c.strip() for c in bonus.weapon_types.split(",")):
            if code and code not in codes:
                codes.append(code)
    return ", ".join(f"{code} = {wb.WEAPON_TYPE_NAMES.get(code, code)}" for code in codes)


def _render_card(number: int, row_id: int) -> None:
    ss = st.session_state

    def key(field):
        return _key(row_id, field)

    ss.setdefault(key("weapon_type"), tm.FIREARM)
    weapon_type = ss[key("weapon_type")]
    firearm = weapon_type != tm.MELEE

    # Firearms and melee weapons have different Base weapon lists. When the type is switched, bring back the
    # base weapon last chosen for that type (or none), so a stale name from the other list is never shown.
    options = base_weapon_options(weapon_type)
    previous_type = ss.get(key("_type_prev"))
    if previous_type is not None and previous_type != weapon_type:
        ss[key("base_weapon")] = ss.get(key("_keep_" + weapon_type))
    elif ss.get(key("base_weapon")) not in options:
        ss[key("base_weapon")] = None
    base = ss.get(key("base_weapon"))
    if base is not None:
        ss[key("_keep_" + weapon_type)] = base
    # Fill the firing details when a firearm base weapon is picked (or the row returns to Firearm).
    if firearm and base in WEAPON_PRESETS and (
            base != ss.get(key("_base_prev")) or previous_type == tm.MELEE):
        rof_min, rof_max, clip_size, _ammo = WEAPON_PRESETS[base]
        ss[key("rate_of_fire_min")], ss[key("rate_of_fire_max")], ss[key("clip_size")] = rof_min, rof_max, clip_size
    ss[key("_base_prev")], ss[key("_type_prev")] = base, weapon_type

    # Default name: keep following the base weapon and bonuses until the user types their own.
    automatic = automatic_name({field: ss.get(key(field)) for field in RECORD_KEYS} | {"weapon_type": weapon_type})
    current_name = ss.get(key("name")) or ""
    if not current_name.strip() or current_name == ss.get(key("_auto"), ""):
        ss[key("name")] = automatic
    ss[key("_auto")] = automatic

    with st.container(border=True):
        st.markdown(f"**{(ss.get(key('name')) or '').strip() or f'Weapon {number}'}**")
        # One wrapping row of controls: on a phone they flow onto as many lines as they need.
        with st.container(horizontal=True, vertical_alignment="center", key=key("row_header")):
            st.radio("Type", list(tm.WEAPON_TYPES), key=key("weapon_type"), horizontal=True,
                     label_visibility="collapsed", width="content",
                     help="Firearm uses rate of fire, clip size and reloads. Melee attacks once per turn with "
                          "unlimited ammo, so it has no rate of fire or clip.")
            choices = _history_choices()
            with st.popover("From history", icon=":material/history:", width="content",
                            help="Fill this form with a weapon you calculated before."):
                if choices:
                    st.selectbox("Saved weapon", list(choices), index=None, key=key("history_pick"),
                                 placeholder="Search your history",
                                 help="Newest first. Type to search by name.")
                    st.button("Import into this weapon", key=key("history_import"), width="stretch",
                              disabled=ss.get(key("history_pick")) is None, on_click=import_from_history,
                              args=(row_id, ss.get(key("history_pick"))),
                              help="Replaces everything in this form with the saved weapon's specifications.")
                else:
                    st.caption("Nothing in your history yet. Calculate a weapon and it will appear here.")
            torn_choices = _torn_choices()
            with st.popover("Torn", icon=":material/cloud_download:", width="content",
                            help="Fill this form from one of your Ranked War weapons on the Torn Item Market."):
                if torn_choices:
                    st.selectbox("My Ranked War weapon", list(torn_choices), index=None, key=key("torn_pick"),
                                 placeholder="Search your listings", help="Type to search by name or bonus.")
                    st.button("Import into this weapon", key=key("torn_import"), width="stretch",
                              disabled=ss.get(key("torn_pick")) is None, on_click=import_from_torn,
                              args=(row_id, ss.get(key("torn_pick"))))
                else:
                    st.caption("Enter your API key under Torn API in the sidebar and press Load my listings.")
            st.button("Copy", key=key("copy"), icon=":material/content_copy:", on_click=duplicate_row,
                      args=(row_id,), help="Duplicate this weapon", width="content")
            st.button("Remove", key=key("remove"), icon=":material/delete:", on_click=remove_row,
                      args=(row_id,), help="Remove this weapon", width="content")

        main_row = st.container(key=key("row_main"))
        if firearm:
            base_col, damage_col, accuracy_col, clip_col = main_row.columns([3, 1.4, 1.4, 1.2])
            base_col.selectbox("Base weapon", options, index=None, key=key("base_weapon"),
                               placeholder="Select a base weapon",
                               help="Fills in the rate of fire and clip size. Type to search.")
            clip_col.number_input("Clip size", value=None, min_value=1, step=1, format="%d",
                                  key=key("clip_size"),
                                  help="Rounds per clip. Filled in from the base weapon; edit to override.")
        else:
            base_col, damage_col, accuracy_col = main_row.columns([3, 1.4, 1.4])
            base_col.selectbox("Base weapon", options, index=None, key=key("base_weapon"),
                               placeholder="Select a melee weapon",
                               help="Only names the weapon. Melee weapons have no rate of fire or clip size; "
                                    "enter the damage and accuracy yourself. Type to search.")
        damage_col.number_input("Damage", value=None, min_value=0.1, step=0.1, format="%.2f",
                                placeholder="e.g. 70.50", key=key("weapon_damage"))
        accuracy_col.number_input("Accuracy", value=None, min_value=0.0, step=0.1, format="%.2f",
                                  placeholder="e.g. 59.50", key=key("weapon_accuracy"))

        bonus_1_col, pct_1_col, bonus_2_col, pct_2_col = st.container(key=key("row_bonus")).columns([3, 1.4, 3, 1.4])
        for slot, (bonus_col, pct_col) in enumerate(((bonus_1_col, pct_1_col), (bonus_2_col, pct_2_col)), start=1):
            bonus_col.selectbox(f"Bonus {slot}", wb.options(), index=None, key=key(f"bonus_{slot}"),
                                placeholder="None",
                                help="Optional. Only bonuses the calculation uses are listed; the full dictionary is "
                                     "below the weapon forms.")
            pct_col.number_input(f"Bonus {slot} %", value=None, min_value=0.0, step=1.0, format="%.1f",
                                 placeholder="%", disabled=ss.get(key(f"bonus_{slot}")) is None,
                                 key=key(f"bonus_{slot}_pct"))

        record = {field: ss.get(key(field)) for field in RECORD_KEYS}
        chosen = []
        for slot in (1, 2):
            bonus = wb.lookup(record[f"bonus_{slot}"])
            if bonus is not None and bonus not in chosen:
                chosen.append(bonus)
        if chosen:
            st.caption("Weapon bonus dictionary")
            st.table(_dictionary_frame(chosen))
            st.caption("Weapon types: " + _type_legend(chosen))
        if firearm and any(b.name in SINGLE_CLIP_BONUSES for b in chosen):
            st.caption(":blue[Specialist: this weapon gets a single clip, so it never reloads and the fight "
                       "switches to the baseline weapon once the clip is empty.]")
        for message in bonus_problems(record):
            st.caption(f":red[{message}.]")
        for message in range_notes(record):
            st.caption(f":orange[{message}]")

        st.text_input("Weapon name", key=key("name"),
                      help="Filled in from the base weapon and bonuses. Type your own to rename it; "
                           "clear it to go back to the automatic name.")
        if firearm:
            with st.expander("Firing details", expanded=False):
                st.caption("Filled in from the base weapon. Edit to override.")
                rof_min_col, rof_max_col = st.columns(2)
                rof_min_col.number_input("RoF min", value=None, min_value=1, step=1, format="%d",
                                         key=key("rate_of_fire_min"))
                rof_max_col.number_input("RoF max", value=None, min_value=1, step=1, format="%d",
                                         key=key("rate_of_fire_max"))


def render_forms(starting_cards: int = 2) -> None:
    """Draw one form per weapon plus the Add button."""
    if "wf_ids" not in st.session_state:
        for _ in range(starting_cards):
            add_row()
    for number, row_id in enumerate(list(st.session_state["wf_ids"]), start=1):
        _render_card(number, row_id)
    if not st.session_state["wf_ids"]:
        st.info("No weapons yet. Add one to start comparing.")
    st.button("Add weapon", icon=":material/add:", on_click=add_row)
