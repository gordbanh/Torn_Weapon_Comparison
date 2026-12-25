"""The Bonus dictionary tab: find a weapon bonus by name, weapon type, effect type or what it does."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import torn_model as tm
import weapon_bonuses as wb

ALL = "All"


def _split_types(bonus) -> list[str]:
    return [code.strip() for code in bonus.weapon_types.split(",") if code.strip()]


def _how_modelled(bonus) -> str:
    if not wb.is_calculated(bonus):
        return "Not yet"
    return "Simulated" if bonus.field in tm.STATEFUL_FIELDS else "Exact"


def _frame(bonuses) -> pd.DataFrame:
    return pd.DataFrame([{
        "Effect": b.name,
        "Weapon types": ", ".join(wb.WEAPON_TYPE_NAMES.get(code, code) for code in _split_types(b)),
        "Codes": b.weapon_types,
        "Effect type": b.effect_type,
        "Description": b.description,
        "Full range": b.full_range, "Yellow": b.yellow, "Orange": b.orange, "Red": b.red,
        "In calculation": "Yes" if wb.is_calculated(b) else "Not yet",
        "Method": _how_modelled(b),
    } for b in bonuses])


BUNKER_BUCKS_COLUMNS = ["Yellow", "Orange", "Orange (x2)", "Red", "Red (x2)"]
BUNKER_BUCKS = [
    ("Small (Pistol/SMG)", 4, 12, 18, 36, 54),
    ("Melee (Clubbing/Piercing/Slashing)", 6, 18, 27, 54, 81),
    ("Medium (Shotgun/Rifle)", 10, 30, 45, 90, 135),
    ("Heavy (Machine Gun/Artillery)", 14, 42, 63, 126, 189),
    ("Armor", 12, 36, None, 108, None),
]
# Column colours: (light theme background, dark theme friendly text stays readable on all of them)
BUNKER_BUCKS_COLORS = {
    "Yellow": "rgba(250, 204, 21, 0.45)",
    "Orange": "rgba(249, 115, 22, 0.40)",
    "Orange (x2)": "rgba(234, 88, 12, 0.62)",
    "Red": "rgba(239, 68, 68, 0.42)",
    "Red (x2)": "rgba(185, 28, 28, 0.66)",
}


def bunker_bucks_frame() -> pd.DataFrame:
    return pd.DataFrame(BUNKER_BUCKS, columns=["Item Type"] + BUNKER_BUCKS_COLUMNS)


def render_bunker_bucks() -> None:
    st.subheader("Bunker Bucks Table")
    st.caption("Bunker Bucks for each item type, by bonus colour. (x2) is the double-bonus value.")
    frame = bunker_bucks_frame()
    styled = (frame.style
              .apply(lambda column: [f"background-color: {BUNKER_BUCKS_COLORS[column.name]};"] * len(column),
                     subset=BUNKER_BUCKS_COLUMNS)
              .format({c: lambda v: "N/A" if pd.isna(v) else f"{int(v)}" for c in BUNKER_BUCKS_COLUMNS}))
    st.dataframe(styled, hide_index=True, width="stretch")


def render() -> None:
    st.subheader("Weapon bonus dictionary")
    st.caption("Look up any weapon bonus. Narrow the list with the dropdowns, or type part of a name or "
               "description. Bonuses marked *In calculation: Yes* can be chosen on the weapon forms; the rest are "
               "listed for reference.")
    frame = _frame(wb.BONUSES)

    search_col, type_col, effect_col, status_col = st.columns([2, 1.6, 1.4, 1.4])
    search = search_col.text_input("Search", placeholder="name or what it does", key="dict_search")
    type_options = [ALL] + [f"{name} ({code})" for code, name in wb.WEAPON_TYPE_NAMES.items()]
    chosen_type = type_col.selectbox("Weapon type", type_options, key="dict_type")
    effect_options = [ALL] + sorted(frame["Effect type"].unique())
    chosen_effect = effect_col.selectbox("Effect type", effect_options, key="dict_effect")
    chosen_status = status_col.selectbox(
        "In calculation", [ALL, "Yes", "Not yet", "Exact only", "Simulated only"], key="dict_status",
        help="Yes: usable on the weapon forms. Exact / Simulated: how the fight is solved when the bonus is used.")

    mask = pd.Series(True, index=frame.index)
    if search.strip():
        needle = search.strip().lower()
        mask &= (frame["Effect"] + " " + frame["Description"]).str.lower().str.contains(needle, regex=False)
    if chosen_type != ALL:
        code = chosen_type.rsplit("(", 1)[1].rstrip(")")
        mask &= frame["Codes"].apply(lambda codes: code in [c.strip() for c in codes.split(",")])
    if chosen_effect != ALL:
        mask &= frame["Effect type"] == chosen_effect
    if chosen_status in ("Yes", "Not yet"):
        mask &= frame["In calculation"] == chosen_status
    elif chosen_status == "Exact only":
        mask &= frame["Method"] == "Exact"
    elif chosen_status == "Simulated only":
        mask &= frame["Method"] == "Simulated"
    shown = frame[mask].reset_index(drop=True)

    if shown.empty:
        st.info("No bonus matches those filters.")
        st.divider()
        render_bunker_bucks()
        return

    pick = st.selectbox(f"Bonus ({len(shown)} match{'es' if len(shown) != 1 else ''})", shown["Effect"],
                        key="dict_pick", help="Choose one to see its full entry.")
    row = shown[shown["Effect"] == pick].iloc[0]
    with st.container(border=True):
        st.markdown(f"### {row['Effect']}")
        st.write(row["Description"])
        left, right = st.columns(2)
        left.markdown(f"**Weapon types:** {row['Weapon types']} ({row['Codes']})")
        left.markdown(f"**Effect type:** {row['Effect type']}")
        right.markdown(f"**In calculation:** {row['In calculation']}"
                       + ("" if row["Method"] == "Not yet" else f" ({row['Method'].lower()} solver)"))
        yellow, orange, red, full = st.columns(4)
        full.metric("Full range", row["Full range"])
        yellow.metric("🟡 Yellow", row["Yellow"])
        orange.metric("🟠 Orange", row["Orange"])
        red.metric("🔴 Red", row["Red"])

    st.markdown("**All matching bonuses**")
    st.dataframe(shown.drop(columns=["Codes"]), hide_index=True, width="stretch",
                 height=min(460, 38 * (len(shown) + 1)))
    st.caption("Weapon types: " + ", ".join(f"{code} = {name}" for code, name in wb.WEAPON_TYPE_NAMES.items()))

    st.divider()
    render_bunker_bucks()
