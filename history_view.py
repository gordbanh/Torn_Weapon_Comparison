"""The History tab: every weapon you have calculated, with filters, and a way to bring one back."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

import torn_model as tm


def _bonus_text(entry: dict, slot: int) -> str:
    name, percent = entry.get(f"bonus_{slot}"), entry.get(f"bonus_{slot}_pct")
    if not name:
        return ""
    return f"{name} {percent:g}%" if percent is not None else name


def history_frame(entries: dict) -> pd.DataFrame:
    rows = []
    for entry_id, entry in entries.items():
        result = entry.get("result") or {}
        rows.append({
            "id": entry_id,
            "When (UTC)": entry.get("created_at", "")[:16].replace("T", " "),
            "Weapon": entry.get("weapon_name", ""),
            "Type": entry.get("weapon_type", ""),
            "Base weapon": entry.get("base_weapon") or "",
            "Bonus 1": _bonus_text(entry, 1),
            "Bonus 2": _bonus_text(entry, 2),
            "Expected TTK": result.get("expected_turns_to_kill"),
            "Score": entry.get("score"),
            "Scored against": entry.get("score_reference", ""),
            "Hit chance %": None if result.get("hit_probability") is None else result["hit_probability"] * 100,
            "Avg damage per hit": result.get("expected_damage_per_hit"),
            "Method": ("Exact" if result.get("standard_error") is None
                       else f"Simulated ±{result['standard_error']:.2f}"),
            "Attacker": entry.get("attacker_preset", ""),
            "Defender": entry.get("defender_preset", ""),
            "Armor": entry.get("armor", ""),
            "Model": entry.get("model_version", ""),
        })
    return pd.DataFrame(rows)


def _add_to_forms(weapon_form, records: list[dict]) -> None:
    loaded, _notes = weapon_form.migrate_records(records)
    existing = weapon_form.current_records()
    if all(weapon_form.is_blank(record) for record in existing):
        weapon_form.load_records(loaded)
    else:
        for record in loaded:
            weapon_form.add_row(record)
    st.session_state["history_message"] = (
        "success", f"Added {len(loaded)} weapon(s) to the Calculator tab. Press Calculate there to run them again.")


def _use_settings(entry: dict, set_field_states, player_fields, defender_fields) -> None:
    set_field_states("player", player_fields, entry.get("player", {}))
    set_field_states("defender", defender_fields, entry.get("defender", {}))
    if entry.get("armor"):
        st.session_state["armor_choice_pending"] = entry["armor"]
    st.session_state["history_message"] = (
        "success", "Attacker and Defender settings copied to the Calculator tab (the preset dropdowns will say "
                   "modified if they no longer match a saved preset).")


def _delete(store, ids: list[str]) -> None:
    store.delete("history", ids)
    st.session_state["history_message"] = ("success", f"Deleted {len(ids)} history entr{'y' if len(ids) == 1 else 'ies'}.")


def render(store, weapon_form, set_field_states, player_fields, defender_fields) -> None:
    entries = store.get("history")
    st.subheader("History")
    st.caption("Every weapon you calculate is recorded here with the settings it was calculated under. "
               "Calculating the same weapon and settings again just updates its date. "
               f"Storage: local file; database {store.status}.")
    message = st.session_state.pop("history_message", None)
    if message:
        getattr(st, message[0])(message[1])
    if not entries:
        st.info("Nothing here yet. Calculate some weapons and they will appear.")
        return

    frame = history_frame(entries)
    bonuses = sorted({b.rsplit(" ", 1)[0] for col in ("Bonus 1", "Bonus 2")
                      for b in frame[col] if b})
    search_col, type_col, bonus_col = st.columns([2, 1.2, 2])
    search = search_col.text_input("Search", placeholder="weapon, base weapon or bonus", key="history_search")
    types = type_col.multiselect("Type", sorted(frame["Type"].unique()), key="history_types")
    chosen_bonuses = bonus_col.multiselect("Has bonus", bonuses, key="history_bonuses")
    attacker_col, defender_col, sort_col = st.columns([2, 2, 1.5])
    attackers = attacker_col.multiselect("Attacker", sorted(frame["Attacker"].unique()), key="history_attackers")
    defenders = defender_col.multiselect("Defender", sorted(frame["Defender"].unique()), key="history_defenders")
    order = sort_col.selectbox("Sort by", ["Newest first", "Oldest first", "Fastest kill", "Highest score"],
                               key="history_sort")
    current_only = st.checkbox(f"Only results from the current model version ({tm.MODEL_VERSION})",
                               key="history_current_only",
                               help="Results from older model versions were calculated with different rules, so "
                                    "their numbers may not be comparable with new ones.")

    mask = pd.Series(True, index=frame.index)
    if search.strip():
        needle = search.strip().lower()
        haystack = (frame["Weapon"] + " " + frame["Base weapon"] + " " + frame["Bonus 1"] + " "
                    + frame["Bonus 2"]).str.lower()
        mask &= haystack.str.contains(needle, regex=False)
    if types:
        mask &= frame["Type"].isin(types)
    for bonus in chosen_bonuses:
        mask &= frame["Bonus 1"].str.startswith(bonus + " ") | frame["Bonus 2"].str.startswith(bonus + " ")
    if attackers:
        mask &= frame["Attacker"].isin(attackers)
    if defenders:
        mask &= frame["Defender"].isin(defenders)
    if current_only:
        mask &= frame["Model"] == tm.MODEL_VERSION
    shown = frame[mask]
    shown = {
        "Newest first": shown.sort_values("When (UTC)", ascending=False, kind="stable"),
        "Oldest first": shown.sort_values("When (UTC)", kind="stable"),
        "Fastest kill": shown.sort_values("Expected TTK", kind="stable"),
        "Highest score": shown.sort_values("Score", ascending=False, kind="stable"),
    }[order].reset_index(drop=True)

    st.caption(f"Showing {len(shown)} of {len(frame)} entries. Click the box at the left of a row to select it "
               "(several rows can be selected).")
    event = st.dataframe(
        shown.drop(columns="id"), hide_index=True, width="stretch", on_select="rerun",
        selection_mode="multi-row", key="history_table",
        column_config={
            "Expected TTK": st.column_config.NumberColumn(format="%.2f", help="Expected turns to kill (lower is better)."),
            "Score": st.column_config.NumberColumn(format="%.1f", help="100 x reference TTK / this TTK, using the "
                                                                       "reference named in Scored against."),
            "Hit chance %": st.column_config.NumberColumn(format="%.1f"),
            "Avg damage per hit": st.column_config.NumberColumn(format="%,.1f"),
        })
    selected_ids = [shown.loc[i, "id"] for i in event.selection.rows if i < len(shown)]
    selected = [entries[i] for i in selected_ids]

    add_col, settings_col, delete_col, download_col = st.columns(4)
    add_col.button("Add to weapon forms", disabled=not selected, width="stretch", key="history_add",
                   on_click=_add_to_forms, args=(weapon_form, [e["record"] for e in selected]),
                   help="Copies the selected weapons into the Calculator tab so you can edit or recalculate them.")
    settings_col.button("Use its Attacker and Defender", disabled=len(selected) != 1, width="stretch",
                        key="history_settings", on_click=_use_settings,
                        args=(selected[0] if len(selected) == 1 else {}, set_field_states, player_fields,
                              defender_fields),
                        help="Select one row to copy the attacker and defender numbers it was calculated with.")
    delete_col.button("Delete selected", disabled=not selected, width="stretch", key="history_delete",
                      on_click=_delete, args=(store, selected_ids))
    download_col.download_button("Download table (CSV)", shown.drop(columns="id").to_csv(index=False),
                                 file_name="torn_history.csv", mime="text/csv", width="stretch",
                                 disabled=shown.empty)

    if len(selected) == 1:
        entry = selected[0]
        with st.expander(f"Settings used for {entry['weapon_name']}", expanded=True):
            left, right = st.columns(2)
            left.markdown("**Attacker**")
            left.json(entry.get("player", {}), expanded=False)
            right.markdown("**Defender**")
            right.json({k: entry.get("defender", {}).get(k) for k in
                        ("life", "defense", "defense_bonus_pct", "dexterity", "dexterity_bonus_pct")} | {
                            "armor set": entry.get("armor")}, expanded=False)
