# Torn weapon calculator

Compares weapons (Bleed / Deadeye / Expose) by expected turns to kill.

## Run

    pip install -r requirements.txt
    streamlit run app.py

## Files

- `torn_model.py` - the model. `run_combat(player, defender, weapon)` is a pure function.
  Inputs are the `Player`, `Defender` and `Weapon` dataclasses. `python torn_model.py`
  prints the default comparison table.
- `weapon_presets.py` - default rate of fire and clip size for 82 Torn weapons, used by the Base weapon
  dropdown. Edit or add rows here to change the presets.
- `body_map.py` - draws the body-part diagram used in the Per-hit damage breakdown (an SVG string, no Streamlit needed).
- `app.py` - the Streamlit UI. Attacker and Defender inputs are generated from the `*_FIELDS` lists at the top; weapon comparison is the primary page workflow.

## Changing things

- New attacker/defender stat: add a field to the dataclass in `torn_model.py`, use it in the
  model, then add one line to `PLAYER_FIELDS` / `DEFENDER_FIELDS` in `app.py`.
- New weapon bonus: add a field to `Weapon`, add its column to `WEAPON_COLUMNS` and the
  `column_config` in `app.py`, and read it in `parse_weapons`.
- Damage bonuses are additive: player Damage bonus % + the weapon's Damage bonus % column
  (Powerful, Specialist). Deadeye is separate and multiplicative: it multiplies the critical
  damage multiplier (head, throat, heart), so Deadeye 100 doubles critical hit damage.
- Puncture is a per-hit chance to ignore armor completely. It is separate from the sidebar's
  Armor penetration %, which removes a share of armor on every hit.
- A weapon's Penetrate % adds to the sidebar's Armor penetration % (total capped at 100%).
- Armor sets: pick one in the sidebar's Armor set dropdown; edit or add sets in the "Armor sets (edit)" section on the main page.
  Each set has a body and head armor value plus a coverage % for each body part (head, throat, heart,
  chest, stomach, groin, arm, hand, leg, foot; left and right share a value). Coverage % is the chance a
  hit on that part lands on armor (otherwise no armor applies).
  Edits last for the browser session; use Download settings to keep them, or edit `DEFAULT_ARMOR_SETS`
  in `torn_model.py` to change the built-in presets for everyone.
- Melee weapons: set a row's Type to Melee. It uses the same damage and bonus rules as a firearm but attacks once per
  turn with unlimited ammo, so RoF min, RoF max, Clip size, reloads and the fallback weapon do not apply (those cells are
  ignored). The calculation is `solve_unlimited_ammo()` in `torn_model.py`; `Weapon.weapon_type` is "Firearm" or "Melee".
- Base weapon: pick a weapon in the Weapons table to fill in RoF min, RoF max and Clip size. Those fields are hidden by default and can be shown with the advanced firing details toggle; they remain editable. Damage and accuracy are not filled in.
- Large stats (strength, speed, defense, dexterity, life) are text boxes that accept and show commas.
- Default stat values live in the dataclasses. The Weapons table starts empty so you can add only the weapons you want to compare. Historical model presets remain defined in `torn_model.py` but are not automatically loaded into the editor.

- Benchmark and Score: Score is 100 x benchmark TTK / the weapon's TTK. The benchmark is `BENCHMARK_WEAPON` in
  `torn_model.py`: a base ArmaLite M-15A4 with no bonuses (70.5 damage, 59.5 accuracy), whose rate of fire (3-5)
  and clip size (15) are read from `weapon_presets.py`. It is calculated with the same fight settings as your
  weapons, scores 100, and appears as a blue row. The "Score against the benchmark weapon" checkbox turns it off,
  and Score then falls back to 100 for the best weapon in the run.
- Body-part view: the Per-hit damage breakdown shows a body diagram (a card per body part joined to the figure by dashed lines) and a table from `body_part_breakdown()` in
  `torn_model.py`. It reuses the same damage cases as the TTK calculation, so the hit chances sum to 100% and the
  damage shares sum to 100%. Bleed is not included.

## Notes

- Each weapon takes about 7-15 seconds (two dynamic-programming passes). Results are cached
  while the app is running, so changing one weapon only recomputes that one.
- "Also compute ammo depletion %" off roughly halves the time.
- Hosting: push the folder to GitHub and deploy on Streamlit Community Cloud (free).
