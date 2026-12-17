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
- `app.py` - the Streamlit UI. Attacker and Defender inputs are generated from the `*_FIELDS` lists at the top; weapon comparison is the primary page workflow.

## Changing things

- New attacker/defender stat: add a field to the dataclass in `torn_model.py`, use it in the
  model, then add one line to `PLAYER_FIELDS` / `DEFENDER_FIELDS` in `app.py`.
- New weapon bonus: add a field to `Weapon`, add its column to `WEAPON_COLUMNS` and the
  `column_config` in `app.py`, and read it in `parse_weapons`.
- Weapon type: `Weapon.weapon_type` is `Firearm` or `Melee` (defaults to `Firearm` for older settings). Both types share hit, damage, armor, critical-hit, and bonus calculations. Melee ignores RoF and clip size and has unlimited attacks; it never reloads, depletes ammo, or switches to fallback.
- Fallback weapons: a firearm can switch to a firearm or melee fallback when its ammo runs out. Fallback weapons support Bleed, Deadeye, Expose, Damage bonus, Puncture, and Penetrate. A melee fallback has unlimited attacks.
- Per-hit body breakdown: the 10 displayed locations aggregate left/right limbs from the original hit table. Hit probability and conditional damage are calculated from the same armor and bonus rules as the combat model.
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
- Base weapon: pick a weapon in the Weapons table to fill in RoF min, RoF max and Clip size. Those fields are hidden by default and can be shown with the advanced firing details toggle; they remain editable. Damage and accuracy are not filled in.
- Large stats (strength, speed, defense, dexterity, life) are text boxes that accept and show commas.
- Default stat values live in the dataclasses. The Weapons table starts empty so you can add only the weapons you want to compare. Historical model presets remain defined in `torn_model.py` but are not automatically loaded into the editor.

## Notes

- Firearm comparisons use dynamic programming; melee uses an unlimited-ammo expected-turn solver. Results are cached
  while the app is running, so changing one weapon only recomputes that one.
- "Also compute ammo depletion %" off roughly halves the time.
- Hosting: push the folder to GitHub and deploy on Streamlit Community Cloud (free).
