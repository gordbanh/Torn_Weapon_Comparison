"""Streamlit UI for the Torn weapon comparison model.

Run with:  streamlit run app.py

To add or rename an input, edit PLAYER_FIELDS / DEFENDER_FIELDS / FALLBACK_FIELDS
below (and the matching dataclass in torn_model.py). The widgets are generated
from those lists.
"""
from __future__ import annotations

import json
import math
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict

import altair as alt
import pandas as pd
import streamlit as st

import torn_model as tm
from weapon_presets import WEAPON_PRESETS

st.set_page_config(page_title="Torn weapon calculator", page_icon="🎯", layout="wide")

# ---------------------------------------------------------------------------
# Input definitions: (attribute, label, help, min, max, step, kind)
# ---------------------------------------------------------------------------

PLAYER_FIELDS = [
    ("strength", "Strength (base)", "Battle stat before bonuses.", 1, None, 10_000_000, "bigint"),
    ("strength_bonus_pct", "Strength bonus %", "Passive + faction etc.", 0.0, None, 1.0, "float"),
    ("speed", "Speed (base)", "Battle stat before bonuses. Drives hit chance.", 1, None, 10_000_000, "bigint"),
    ("speed_bonus_pct", "Speed bonus %", None, 0.0, None, 1.0, "float"),
    ("accuracy_bonus", "Accuracy bonus", "Flat points added to the weapon's accuracy.", 0.0, None, 0.5, "float"),
    ("damage_bonus_pct", "Damage bonus %", "Mastery + weapon exp + education + property + faction.", 0.0, None, 1.0, "float"),
    ("throat_damage_pct", "Throat damage bonus %", "Extra damage on throat hits only.", 0.0, None, 1.0, "float"),
    ("crit_rate_pct", "Crit rate % (before Expose)", "Base critical hit rate.", 0.0, 100.0, 1.0, "float"),
    ("armor_penetration_pct", "Armor penetration %", "e.g. piercing ammo.", 0.0, 100.0, 5.0, "float"),
    ("clip_count", "Clips (incl. loaded)", "Total clips, including the one in the gun.", 1, None, 1, "int"),
    ("ammo_conservation_pct", "Ammo conservation %", "Education + Recoil Pad etc.", 0.0, 100.0, 5.0, "float"),
]

DEFENDER_FIELDS = [
    ("life", "Life", None, 1, None, 250, "bigint"),
    ("defense", "Defense (base)", None, 1, None, 10_000_000, "bigint"),
    ("defense_bonus_pct", "Defense bonus %", None, 0.0, None, 1.0, "float"),
    ("dexterity", "Dexterity (base)", "Drives the attacker's hit chance.", 1, None, 10_000_000, "bigint"),
    ("dexterity_bonus_pct", "Dexterity bonus %", None, 0.0, None, 1.0, "float"),
]

FALLBACK_FIELDS = [
    ("weapon_damage", "Damage", None, 0.1, None, 1.0, "float"),
    ("weapon_accuracy", "Accuracy", None, 0.0, None, 1.0, "float"),
    ("rate_of_fire_min", "Rate of fire min", None, 1, None, 1, "int"),
    ("rate_of_fire_max", "Rate of fire max", None, 1, None, 1, "int"),
    ("clip_size", "Clip size", None, 1, None, 1, "int"),
    ("bleed_proc_chance", "Bleed %", None, 0.0, 100.0, 1.0, "float"),
    ("deadeye_damage_bonus", "Deadeye %", None, 0.0, None, 1.0, "float"),
    ("expose_crit_bonus", "Expose %", None, 0.0, None, 1.0, "float"),
    ("damage_bonus_pct", "Damage bonus %", None, 0.0, None, 1.0, "float"),
    ("puncture_chance", "Puncture %", None, 0.0, 100.0, 1.0, "float"),
    ("penetrate_bonus_pct", "Penetrate %", None, 0.0, 100.0, 1.0, "float"),
]

TEXT_WEAPON_COLUMNS = ["name", "base_weapon", "weapon_type"]
NUMERIC_WEAPON_COLUMNS = ["weapon_damage", "weapon_accuracy", "rate_of_fire_min",
                          "rate_of_fire_max", "clip_size", "bleed_proc_chance",
                          "deadeye_damage_bonus", "expose_crit_bonus", "damage_bonus_pct", "puncture_chance",
                          "penetrate_bonus_pct"]
WEAPON_COLUMNS = TEXT_WEAPON_COLUMNS + NUMERIC_WEAPON_COLUMNS
REQUIRED_WEAPON_COLUMNS = NUMERIC_WEAPON_COLUMNS[:5]
INT_WEAPON_COLUMNS = ["rate_of_fire_min", "rate_of_fire_max", "clip_size"]


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------

def parse_big_int(text) -> int:
    """'100,000,000' (or '1e8', or '100 000 000') -> 100000000. Raises ValueError if it is not a number."""
    return int(float(str(text).replace(",", "").replace(" ", "").replace("_", "")))


def set_big_int_state(key: str, number: int) -> None:
    st.session_state[key] = st.session_state[f"{key}__last"] = f"{int(number):,}"


def big_int_input(label: str, key: str, default: int, help_text, min_value: int) -> int:
    """A text box that shows and accepts thousands separators (number_input cannot show commas).

    Typing a valid number reformats it with commas; typing something invalid reverts to the
    last valid value."""
    state = st.session_state
    last_key = f"{key}__last"
    if not isinstance(state.get(key), str):
        state[key] = f"{int(state.get(key, default)):,}"
    state.setdefault(last_key, state[key])

    def normalize():
        try:
            number = parse_big_int(state[key])
            if number < min_value:
                raise ValueError
            state[key] = state[last_key] = f"{number:,}"
        except (ValueError, OverflowError):
            state[key] = state[last_key]

    st.text_input(label, key=key, help=help_text, on_change=normalize)
    return parse_big_int(state[last_key])


def number_widgets(prefix: str, fields, defaults) -> dict:
    """Render one input per field and return {attribute: value}."""
    values = {}
    for attr, label, help_text, min_value, max_value, step, kind in fields:
        default = getattr(defaults, attr)
        # Optional weapon bonuses use None to mean "not equipped". Streamlit's
        # number_input requires a numeric default, so display those as 0 instead.
        if default is None:
            default = 0
        key = f"{prefix}_{attr}"
        if kind == "bigint":
            values[attr] = big_int_input(label, key, int(default), help_text, int(min_value))
        elif kind == "int":
            args = dict(min_value=int(min_value), step=int(step), format="%d")
            if max_value is not None:
                args["max_value"] = int(max_value)
            values[attr] = st.number_input(label, value=int(default), key=key,
                                           help=help_text, **args)
        else:
            args = dict(min_value=float(min_value), step=float(step), format="%.2f")
            if max_value is not None:
                args["max_value"] = float(max_value)
            values[attr] = st.number_input(label, value=float(default), key=key,
                                           help=help_text, **args)
    return values


def clean_weapons_df(df: pd.DataFrame) -> pd.DataFrame:
    """Give a weapons table the expected columns and types (also for older settings files)."""
    df = df.reindex(columns=WEAPON_COLUMNS)
    for column in NUMERIC_WEAPON_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["name"] = df["name"].astype(object)
    df["weapon_type"] = df["weapon_type"].fillna("Firearm").replace("", "Firearm").astype(object)
    df["base_weapon"] = df["base_weapon"].where(df["base_weapon"].isin(WEAPON_PRESETS.keys()), None).astype(object)
    return df


def weapons_to_df(weapons) -> pd.DataFrame:
    return clean_weapons_df(pd.DataFrame([asdict(w) for w in weapons]))


def apply_weapon_presets(edited: pd.DataFrame, base: pd.DataFrame):
    """Apply presets to every row whose Base weapon changed in this editor update.

    Compare by row position rather than DataFrame index. Streamlit's dynamic-row editor can
    reindex rows after additions/deletions; positional comparison keeps preset lookups working
    for every edited row in the same interaction. Manually edited values are preserved on rows
    whose selected base weapon has not changed.
    """
    df = edited.copy().reset_index(drop=True)
    previous_df = base.reset_index(drop=True)
    changed = False

    for position in range(len(df)):
        if df.at[position, "weapon_type"] == "Melee":
            if pd.notna(df.at[position, "base_weapon"]):
                df.at[position, "base_weapon"] = None
                changed = True
            continue
        preset = df.at[position, "base_weapon"]
        if not isinstance(preset, str) or preset not in WEAPON_PRESETS:
            continue

        previous = (
            previous_df.at[position, "base_weapon"]
            if position < len(previous_df)
            else None
        )
        if isinstance(previous, str) and previous == preset:
            continue

        rof_min, rof_max, clip_size, _ammo = WEAPON_PRESETS[preset]
        df.at[position, "rate_of_fire_min"] = rof_min
        df.at[position, "rate_of_fire_max"] = rof_max
        df.at[position, "clip_size"] = clip_size

        name = df.at[position, "name"]
        if not isinstance(name, str) or not name.strip() or name == previous:
            df.at[position, "name"] = preset
        changed = True

    return df, changed


def df_records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> JSON-friendly list of dicts (NaN becomes None)."""
    records = []
    for row in df.to_dict("records"):
        records.append({k: (None if isinstance(v, float) and math.isnan(v) else v)
                        for k, v in row.items()})
    return records


def parse_weapons(df: pd.DataFrame):
    """Turn the editor table into Weapon objects. Returns (weapons, errors)."""
    weapons, errors, seen = [], [], {}
    for index, row in df.iterrows():
        if row.isna().all():
            continue
        label = row["name"] if isinstance(row["name"], str) and row["name"].strip() else f"Row {index + 1}"
        required = ["weapon_damage", "weapon_accuracy"]
        if row.get("weapon_type", "Firearm") != "Melee":
            required += ["rate_of_fire_min", "rate_of_fire_max", "clip_size"]
        missing = [c for c in required if pd.isna(row[c])]
        if missing:
            errors.append(f"{label}: fill in {', '.join(missing)}.")
            continue
        name = label.strip() if not label.startswith("Row ") else f"Weapon {index + 1}"
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            name = f"{name} ({seen[name]})"

        def optional(column):
            return None if pd.isna(row[column]) else float(row[column])

        base_weapon = row["base_weapon"] if isinstance(row["base_weapon"], str) else None
        weapons.append(tm.Weapon(
            name=name,
            weapon_type=(row.get("weapon_type") if row.get("weapon_type") in ("Firearm", "Melee") else "Firearm"),
            base_weapon=base_weapon,
            weapon_damage=float(row["weapon_damage"]),
            weapon_accuracy=float(row["weapon_accuracy"]),
            rate_of_fire_min=(int(row["rate_of_fire_min"]) if row.get("weapon_type") != "Melee" else 1),
            rate_of_fire_max=(int(row["rate_of_fire_max"]) if row.get("weapon_type") != "Melee" else 1),
            clip_size=(int(row["clip_size"]) if row.get("weapon_type") != "Melee" else 1),
            bleed_proc_chance=optional("bleed_proc_chance"),
            deadeye_damage_bonus=optional("deadeye_damage_bonus"),
            expose_crit_bonus=optional("expose_crit_bonus"),
            damage_bonus_pct=optional("damage_bonus_pct"),
            puncture_chance=optional("puncture_chance"),
            penetrate_bonus_pct=optional("penetrate_bonus_pct"),
        ))
    return weapons, errors


# ---------------------------------------------------------------------------
# Settings save / load
# ---------------------------------------------------------------------------

def apply_uploaded_settings():
    """on_click callback: copy a settings JSON into the widget state."""
    uploaded = st.session_state.get("settings_upload")
    st.session_state.pop("settings_message", None)
    if uploaded is None:
        return
    try:
        data = json.load(uploaded)
        st.session_state["fb_weapon_type"] = data.get("fallback", {}).get("weapon_type", "Firearm")
        for prefix, fields, defaults, section in (
                ("player", PLAYER_FIELDS, tm.Player(), "player"),
                ("defender", DEFENDER_FIELDS, tm.Defender(), "defender"),
                ("fb", FALLBACK_FIELDS, tm.DEFAULT_FALLBACK, "fallback")):
            for attr, _label, _help, _min, _max, _step, kind in fields:
                if attr in data.get(section, {}):
                    key = f"{prefix}_{attr}"
                    if kind == "bigint":
                        set_big_int_state(key, int(data[section][attr]))
                    else:
                        value = data[section][attr]
                        # Optional bonuses are serialized as null when absent;
                        # the corresponding numeric widgets represent that as 0.
                        if value is None:
                            value = 0
                        st.session_state[key] = type(0.0 if kind == "float" else 0)(value)
        if data.get("weapons"):
            st.session_state["weapons_df"] = clean_weapons_df(pd.DataFrame(data["weapons"]))
            st.session_state["weapons_version"] = st.session_state.get("weapons_version", 0) + 1
        if data.get("armor_sets"):
            raw_armor = pd.DataFrame(data["armor_sets"])
            if "body_coverage_pct" in raw_armor.columns:  # older file: one body and one head value
                for part in tm.COVERAGE_PARTS:
                    raw_armor[f"{part}_coverage_pct"] = (
                        raw_armor["head_coverage_pct"] if part == "head" else raw_armor["body_coverage_pct"])
            armor_loaded = raw_armor.reindex(columns=ARMOR_COLUMNS)
            for column in ARMOR_COLUMNS[1:]:
                armor_loaded[column] = pd.to_numeric(armor_loaded[column], errors="coerce")
            st.session_state["armor_sets_df"] = armor_loaded
            st.session_state.pop("armor_editor", None)
        if data.get("armor_choice"):
            st.session_state["armor_choice"] = data["armor_choice"]
        st.session_state["settings_message"] = ("success", "Settings loaded.")
    except Exception as error:  # bad file: tell the user, change nothing else
        st.session_state["settings_message"] = ("error", f"Could not load that file: {error}")


COVERAGE_COLUMNS = [f"{part}_coverage_pct" for part in tm.COVERAGE_PARTS]
ARMOR_COLUMNS = ["name", "body_armor", "head_armor"] + COVERAGE_COLUMNS


def armor_sets_to_df(sets) -> pd.DataFrame:
    df = pd.DataFrame([asdict(a) for a in sets], columns=ARMOR_COLUMNS)
    for column in ARMOR_COLUMNS[1:]:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    return df


def parse_armor_sets(df: pd.DataFrame):
    """Turn the armor table into ArmorSet objects. Returns (sets, errors)."""
    sets, errors, seen = [], [], {}
    for index, row in df.iterrows():
        if row.isna().all():
            continue
        name = row["name"].strip() if isinstance(row["name"], str) and row["name"].strip() else ""
        if not name:
            errors.append(f"Armor row {index + 1}: give the set a name.")
            continue
        missing = [c for c in ARMOR_COLUMNS[1:] if pd.isna(row[c])]
        if missing:
            errors.append(f"{name}: fill in {', '.join(missing)}.")
            continue
        values = {c: float(row[c]) for c in ARMOR_COLUMNS[1:]}
        if values["body_armor"] < 0 or values["head_armor"] < 0:
            errors.append(f"{name}: armor cannot be negative.")
            continue
        if any(not 0 <= values[c] <= 100 for c in COVERAGE_COLUMNS):
            errors.append(f"{name}: coverage must be between 0 and 100.")
            continue
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            name = f"{name} ({seen[name]})"
        sets.append(tm.ArmorSet(name=name, **values))
    return sets, errors


# ---------------------------------------------------------------------------
# Running the model (with a cache shared across reruns)
# ---------------------------------------------------------------------------

@st.cache_resource
def result_store() -> dict:
    return {}


def run_batch(tasks: dict, parallel: bool, progress) -> dict:
    """tasks: {cache_key: args tuple}. Returns {cache_key: result dict or {'error': msg}}."""
    store = result_store()
    out = {k: store[k] for k in tasks if k in store}
    todo = {k: v for k, v in tasks.items() if k not in store}
    done = len(out)
    total = len(tasks)
    progress.progress(done / total if total else 1.0)

    def finish(key, result):
        nonlocal done
        if "error" not in result:
            store[key] = result
        out[key] = result
        done += 1
        progress.progress(done / total, text=f"{done} of {total} weapons done")

    if parallel and len(todo) > 1:
        try:
            workers = min(len(todo), os.cpu_count() or 1)
            with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as pool:
                futures = {pool.submit(tm.run_combat_from_dicts, args): key for key, args in todo.items()}
                for future in as_completed(futures):
                    try:
                        finish(futures[future], future.result())
                    except ValueError as error:
                        finish(futures[future], {"error": str(error)})
            return out
        except Exception:
            todo = {k: v for k, v in todo.items() if k not in out}  # fall back to sequential

    for key, args in todo.items():
        try:
            finish(key, tm.run_combat_from_dicts(args))
        except ValueError as error:
            finish(key, {"error": str(error)})
    return out


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

st.session_state.setdefault("weapons_df", clean_weapons_df(pd.DataFrame(columns=WEAPON_COLUMNS)))
st.session_state.setdefault("weapons_version", 0)
st.session_state.setdefault("armor_sets_df", armor_sets_to_df(tm.DEFAULT_ARMOR_SETS))

with st.sidebar:
    st.header("Settings")
    with st.expander("Edit armor sets", expanded=False):
        st.caption("Manage the armor presets available in the Defender settings. Add rows with the + at the bottom.")
        armor_column_config = {
            "name": st.column_config.TextColumn("Set"),
            "body_armor": st.column_config.NumberColumn(
                "Body armor", min_value=0.0, format="%.1f", help="Armor on every part except the head."),
            "head_armor": st.column_config.NumberColumn("Head armor", min_value=0.0, format="%.1f"),
        }
        for part in tm.COVERAGE_PARTS:
            armor_column_config[f"{part}_coverage_pct"] = st.column_config.NumberColumn(
                f"{part.title()} cov %", min_value=0.0, max_value=100.0, format="%.1f",
                help=f"Chance a hit on the {part} lands on armor.")
        armor_df = st.data_editor(
            st.session_state["armor_sets_df"], key="armor_editor", num_rows="dynamic",
            hide_index=True, width="stretch", column_config=armor_column_config)
        st.session_state["armor_sets_df"] = armor_df
        armor_sets, armor_errors = parse_armor_sets(armor_df)
        for message in armor_errors:
            st.error(message)

    with st.expander("Fallback weapon (ammo ran out)", expanded=False):
        st.caption("Used when a firearm runs out of ammunition. A melee fallback attacks indefinitely and does not reload.")
        fallback_type = st.selectbox("Weapon type", ["Firearm", "Melee"], key="fb_weapon_type")
        fallback_values = number_widgets("fb", FALLBACK_FIELDS, tm.DEFAULT_FALLBACK)
        fallback_values["weapon_type"] = fallback_type

    st.divider()
    st.subheader("Save / load")

player_values = {}
defender_values = {}

# ---------------------------------------------------------------------------
# Main page
# ---------------------------------------------------------------------------

st.title("🎯 Torn weapon calculator")
st.caption("Add the weapons you want to compare, then calculate expected turns to kill.")

with st.expander("Fight settings · Attacker and Defender", expanded=False):
    attacker_col, defender_col = st.columns(2, gap="large")
    with attacker_col:
        st.markdown("#### Attacker")
        player_values = number_widgets("player", PLAYER_FIELDS, tm.Player())
    with defender_col:
        st.markdown("#### Defender")
        defender_values = number_widgets("defender", DEFENDER_FIELDS, tm.Defender())
        armor_sets, armor_errors = parse_armor_sets(st.session_state["armor_sets_df"])
        if not armor_sets:
            armor_sets = list(tm.DEFAULT_ARMOR_SETS)
            st.warning("No valid armor sets, so the built-in ones are being used.")
        armor_names = [a.name for a in armor_sets]
        if st.session_state.get("armor_choice") not in armor_names:
            st.session_state.pop("armor_choice", None)
        armor_choice = st.selectbox(
            "Armor set", armor_names, key="armor_choice",
            help="Choose the armor worn by the defender. Edit presets from Settings in the sidebar.")

player = tm.Player(**player_values)
defender = next(a for a in armor_sets if a.name == armor_choice).apply_to(tm.Defender(**defender_values))
fallback = tm.Weapon(name="Fallback", **fallback_values)

with st.sidebar:
    st.caption("One row per armor set. Armor is the armor value; coverage % is how much of each body part the "
               "armor protects, treated as the chance a hit on that part lands on armor (left and right limbs "
               "share a value). Pick the set to fight against with the Armor set dropdown in the sidebar. "
               "Add rows with the + at the bottom of the table.")
armor_df = st.session_state["armor_sets_df"]
armor_sets, armor_errors = parse_armor_sets(armor_df)
if not armor_sets:
    armor_sets = list(tm.DEFAULT_ARMOR_SETS)
    st.warning("No valid armor sets, so the built-in ones are being used.")

st.subheader("Weapons")
st.caption("Add one row per weapon. Select Firearm or Melee; both use the same damage and bonus rules. Melee ignores RoF and clip size. Firearms can use a base preset.")
show_advanced_weapon_columns = st.toggle(
    "Show advanced firing details (RoF min, RoF max, Clip size)",
    value=False,
    help="These columns are hidden by default to keep the weapon editor compact.")
visible_weapon_columns = [
    "name", "weapon_type", "base_weapon", "weapon_damage", "weapon_accuracy",
    "bleed_proc_chance", "deadeye_damage_bonus", "expose_crit_bonus",
    "damage_bonus_pct", "puncture_chance", "penetrate_bonus_pct",
]
if show_advanced_weapon_columns:
    visible_weapon_columns[4:4] = ["rate_of_fire_min", "rate_of_fire_max", "clip_size"]

weapons_editor_key = f"weapons_editor_{st.session_state['weapons_version']}"
weapons_df = st.data_editor(
    st.session_state["weapons_df"],
    key=weapons_editor_key,
    num_rows="dynamic",
    hide_index=True,
    width="stretch",
    column_order=visible_weapon_columns,
    column_config={
        "name": st.column_config.TextColumn("Weapon", help="Any label you like."),
        "weapon_type": st.column_config.SelectboxColumn("Type", options=["Firearm", "Melee"], required=True),
        "base_weapon": st.column_config.SelectboxColumn(
            "Base weapon", options=list(WEAPON_PRESETS), required=False,
            help="Choose a weapon to fill in RoF min, RoF max and Clip size. Enable advanced firing details to view or override them."),
        "weapon_damage": st.column_config.NumberColumn("Damage", min_value=0.1, format="%.2f"),
        "weapon_accuracy": st.column_config.NumberColumn("Accuracy", min_value=0.0, format="%.2f"),
        "rate_of_fire_min": st.column_config.NumberColumn("RoF min", min_value=1, step=1, format="%,d"),
        "rate_of_fire_max": st.column_config.NumberColumn("RoF max", min_value=1, step=1, format="%,d"),
        "clip_size": st.column_config.NumberColumn("Clip size", min_value=1, step=1, format="%,d"),
        "bleed_proc_chance": st.column_config.NumberColumn(
            "Bleed %", min_value=0.0, max_value=100.0, format="%.1f", help="Chance per hit to apply Bleed."),
        "deadeye_damage_bonus": st.column_config.NumberColumn(
            "Deadeye %", min_value=0.0, format="%.1f", help="Multiplies critical hit damage (head, throat, heart). 100 = double."),
        "expose_crit_bonus": st.column_config.NumberColumn(
            "Expose %", min_value=0.0, format="%.1f", help="Extra critical hit rate."),
        "damage_bonus_pct": st.column_config.NumberColumn(
            "Damage bonus %", min_value=0.0, format="%.1f",
            help="Weapon bonus such as Powerful or Specialist. Adds to your player Damage bonus %."),
        "puncture_chance": st.column_config.NumberColumn(
            "Puncture %", min_value=0.0, max_value=100.0, format="%.1f",
            help="Chance per hit to ignore armor completely. Separate from Armor penetration % in the sidebar."),
        "penetrate_bonus_pct": st.column_config.NumberColumn(
            "Penetrate %", min_value=0.0, max_value=100.0, format="%.1f",
            help="Extra armor penetration for this weapon. Adds to Armor penetration % in the sidebar (capped at 100% total)."),
    },
)

weapons_filled, presets_applied = apply_weapon_presets(weapons_df, st.session_state["weapons_df"])
if presets_applied:
    st.session_state["weapons_df"] = weapons_filled
    st.session_state["weapons_version"] += 1
    st.rerun()

options_left, options_right = st.columns(2)
with options_left:
    want_depletion = st.checkbox(
        "Also compute ammo depletion % (firearms only)", value=False,
        help="Chance a firearm runs dry before the kill. Melee weapons have unlimited attacks. Turning this off roughly halves the run time.")
with options_right:
    want_parallel = st.checkbox(
        "Use multiple CPU cores (experimental)", value=False,
        help="Runs weapons in parallel. Helps on a machine with several cores; no use on a 1-core host.")

signature = json.dumps(
    [asdict(player), asdict(defender), asdict(fallback), df_records(weapons_df), want_depletion],
    sort_keys=True, default=str)

run_clicked = st.button("Calculate", type="primary")

if run_clicked:
    weapons, errors = parse_weapons(weapons_df)
    for message in errors:
        st.error(message)
    if not weapons:
        st.warning("Add at least one complete weapon row.")
    else:
        tasks, task_names, task_types, problems = {}, {}, {}, []
        for weapon in weapons:
            try:
                tm.validate(player, defender, weapon, fallback)
            except ValueError as error:
                problems.append(str(error))
                continue
            args = (asdict(player), asdict(defender), weapon.key(), fallback.key(), want_depletion)
            key = json.dumps(args, sort_keys=True)
            tasks[key] = args
            task_names[key] = weapon.name
            task_types[key] = weapon.weapon_type
        for message in problems:
            st.error(message)

        if tasks:
            st.info("The first run takes roughly 15 seconds per weapon; unchanged weapons are cached after that.")
            progress = st.progress(0.0, text="Starting...")
            raw = run_batch(tasks, want_parallel, progress)
            progress.empty()

            reference_rof_min, reference_rof_max, reference_clip, _ = WEAPON_PRESETS["ArmaLite M-15A4"]
            reference_weapon = tm.Weapon(
                name="Reference · Base ArmaLite M-15A4",
                base_weapon="ArmaLite M-15A4",
                weapon_damage=70.5,
                weapon_accuracy=59.5,
                rate_of_fire_min=reference_rof_min,
                rate_of_fire_max=reference_rof_max,
                clip_size=reference_clip,
            )
            reference_args = (asdict(player), asdict(defender), reference_weapon.key(),
                              fallback.key(), want_depletion)
            reference_result = tm.run_combat_from_dicts(reference_args)

            rows = []
            for key, result in raw.items():
                if "error" in result:
                    st.error(f"{task_names[key]}: {result['error']}")
                    continue
                rows.append({
                    "Weapon": task_names[key],
                    "Type": task_types[key],
                    "Expected TTK": result["expected_turns_to_kill"],
                    "Reference TTK": reference_result["expected_turns_to_kill"],
                    "Hit chance %": result["hit_probability"] * 100,
                    "Avg damage per hit": result["expected_damage_per_hit"],
                    "Direct damage per attack": result["direct_damage_per_attack"],
                    "Ammo depleted %": result["ammo_depletion_percent"],
                })
            st.session_state["results"] = {
                "rows": rows, "signature": signature, "armor": armor_choice,
                "reference_ttk": reference_result["expected_turns_to_kill"],
                "reference_name": reference_weapon.name,
            }

# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

saved = st.session_state.get("results")
if saved and saved["rows"]:
    st.subheader("Results")
    if saved["signature"] != signature:
        st.warning("Inputs have changed since these results were calculated. Press Calculate to refresh.")

    results_df = pd.DataFrame(saved["rows"]).sort_values("Expected TTK").reset_index(drop=True)
    best = results_df["Expected TTK"].min()
    results_df.insert(1, "Benchmark score", 100 * results_df["Reference TTK"] / results_df["Expected TTK"])
    results_df = results_df.drop(columns="Reference TTK")
    if results_df["Ammo depleted %"].isna().all():
        results_df = results_df.drop(columns="Ammo depleted %")

    top = results_df.iloc[0]
    st.success(f"Fastest kill: **{top['Weapon']}** at {top['Expected TTK']:.2f} expected turns.")
    st.caption(f"Defender armor set: {saved.get('armor', 'n/a')}")

    styled = results_df.style.highlight_min(
        subset=["Expected TTK"], props="background-color: rgba(46, 160, 67, 0.35);")
    st.dataframe(
        styled, hide_index=True, width="stretch",
        column_config={
            "Expected TTK": st.column_config.NumberColumn(
                "Expected TTK", format="%.2f", help="Expected turns to kill (lower is better)."),
            "Benchmark score": st.column_config.NumberColumn(
                "Benchmark score", format="%.1f", help="100 x fixed Base ArmaLite M-15A4 reference TTK / candidate TTK. 100 matches the reference; higher is better."),
            "Hit chance %": st.column_config.NumberColumn(format="%.1f"),
            "Avg damage per hit": st.column_config.NumberColumn(format="%,.1f"),
            "Direct damage per attack": st.column_config.NumberColumn(
                format="%,.1f", help="Hit chance x average damage per hit. Ignores Bleed damage."),
            "Ammo depleted %": st.column_config.NumberColumn(
                format="%.2f", help="Chance a firearm runs out of ammo before the kill. Melee weapons do not use ammunition."),
        })

    chart_df = results_df.assign(Best=results_df["Expected TTK"] == best)
    chart = (alt.Chart(chart_df)
             .mark_bar()
             .encode(
                 y=alt.Y("Weapon:N", sort="x", title=None),
                 x=alt.X("Expected TTK:Q", title="Expected turns to kill (lower is better)"),
                 color=alt.condition("datum.Best", alt.value("#2ea043"), alt.value("#6e7681")),
                 tooltip=["Weapon", "Type", alt.Tooltip("Expected TTK:Q", format=".2f"),
                          alt.Tooltip("Benchmark score:Q", format=".1f")])
             .properties(height=max(120, 42 * len(chart_df))))
    st.altair_chart(chart, width="stretch")

    with st.expander("How to read this"):
        st.markdown(
            "- **Expected TTK**: expected number of turns (attacks, reloads and Bleed ticks each use a turn) "
            "to take the defender from full life to zero.\n"
            "- **Benchmark score**: relative to the fixed Base ArmaLite M-15A4 reference (70.5 damage, 59.5 accuracy, no bonuses, base ArmaLite firing details). 100 matches the reference; higher is better.\n"
            "- **Ammo depleted %**: chance a firearm runs dry first. A configured fallback takes over; melee weapons do not deplete.\n"
            "- **Direct damage per attack** ignores Bleed, so it understates Bleed weapons.")

    with st.expander("Per-hit damage breakdown"):
        names = list(results_df["Weapon"])
        choice = st.selectbox("Weapon", names)
        weapons_now, _ = parse_weapons(weapons_df)
        selected = next((w for w in weapons_now if w.name == choice), None)
        if selected is None:
            st.caption("That weapon is no longer in the table.")
        else:
            st.caption("Location probabilities and conditional damage are derived from the same combat hit table, armor coverage, and weapon bonuses used by the simulator.")
            parts = tm.build_body_part_breakdown(player, defender, selected)
            by_name = {part["part"]: part for part in parts}
            left_names = ["Head", "Throat", "Heart", "Arm", "Hand"]
            right_names = ["Chest", "Stomach", "Groin", "Leg", "Foot"]
            def callout(name):
                item = by_name[name]
                probability = item["hit_probability_pct"]
                damage = item["expected_damage_when_hit"]
                contribution = item["damage_contribution_pct"]
                return (
                    f'<div class="part-card"><div class="part-head"><b>{name}</b>'
                    f'<span>{probability:.2f}% hit chance</span></div>'
                    f'<div class="part-damage">{damage:,.1f} <small>damage / hit</small></div>'
                    f'<div class="part-track"><div style="width:{contribution:.1f}%"></div></div>'
                    f'<small>{contribution:.1f}% of expected direct damage</small></div>'
                )
            left_html = "".join(callout(name) for name in left_names)
            right_html = "".join(callout(name) for name in right_names)
            st.markdown(
                '<style>.body-breakdown{display:grid;grid-template-columns:1fr 170px 1fr;gap:12px;align-items:center}'
                '.part-card{border:1px solid rgba(128,128,128,.3);border-radius:10px;padding:10px;margin:6px 0}'
                '.part-head{display:flex;justify-content:space-between;gap:8px;font-size:13px}'
                '.part-head span,.part-card small{opacity:.72;font-size:11px}'
                '.part-damage{font-size:20px;font-weight:650;margin:5px 0}'
                '.part-track{height:6px;background:rgba(128,128,128,.2);border-radius:6px;overflow:hidden}'
                '.part-track div{height:100%;background:#2ea043;border-radius:6px}'
                '.body-silhouette{width:100%;height:auto;max-height:430px}'
                '@media(max-width:700px){.body-breakdown{grid-template-columns:1fr}.body-silhouette{max-height:240px}}</style>'
                f'<div class="body-breakdown"><div>{left_html}</div>'
                '<svg class="body-silhouette" viewBox="0 0 180 420" role="img" aria-label="Human body silhouette">'
                '<g fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" opacity=".82">'
                '<circle cx="90" cy="35" r="23" fill="rgba(128,128,128,.18)"/>'
                '<path d="M72 65 Q90 56 108 65 L120 145 L108 205 L100 260 L112 390 M80 260 L68 390 M60 85 L30 190 L18 260 M120 85 L150 190 L162 260 M60 85 Q90 105 120 85 M60 145 L120 145 M72 205 L108 205"/>'
                '<path d="M72 65 L60 85 L50 160 M108 65 L120 85 L130 160"/>'
                '</g><g stroke="currentColor" stroke-width="1.5" stroke-dasharray="3 5" opacity=".55" fill="none"><path d="M0 42 L66 42 M0 115 L66 115 M0 190 L66 190 M0 265 L66 265 M0 340 L66 340 M114 42 L180 42 M114 115 L180 115 M114 190 L180 190 M114 265 L180 265 M114 340 L180 340"/></g><g fill="#2ea043"><circle cx="90" cy="35" r="4"/><circle cx="90" cy="85" r="4"/><circle cx="90" cy="145" r="4"/><circle cx="90" cy="205" r="4"/><circle cx="68" cy="300" r="4"/><circle cx="112" cy="300" r="4"/></g>'
                '</svg><div>' + right_html + '</div></div>',
                unsafe_allow_html=True)
            st.caption("The bars show each location's share of expected direct damage. Bleed is reflected in TTK, not in the per-hit location chart.")

# ---------------------------------------------------------------------------
# Sidebar: save / load settings (after the widgets so it sits at the bottom)
# ---------------------------------------------------------------------------

with st.sidebar:
    settings_blob = json.dumps({
        "player": asdict(player),
        "defender": asdict(defender),
        "armor_sets": df_records(armor_df),
        "armor_choice": armor_choice,
        "fallback": fallback.key(),
        "weapons": df_records(weapons_df),
    }, indent=2)
    st.download_button("Download settings", settings_blob, file_name="torn_settings.json",
                       mime="application/json")
    st.file_uploader("Settings file", type="json", key="settings_upload")
    st.button("Load settings", on_click=apply_uploaded_settings)
    message = st.session_state.get("settings_message")
    if message:
        getattr(st, message[0])(message[1])
