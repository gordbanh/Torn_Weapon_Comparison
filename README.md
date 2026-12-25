# Torn weapon calculator

Compares weapons (Bleed / Deadeye / Expose) by expected turns to kill.

## Run

    pip install -r requirements.txt
    streamlit run app.py

## Files

- `torn_model.py` - the model. `run_combat(player, defender, weapon)` is a pure function.
  Inputs are the `Player`, `Defender` and `Weapon` dataclasses. `python torn_model.py`
  prints the default comparison table.
- `weapon_presets.py` - default rate of fire and clip size for 82 Torn firearms plus a list of 69 melee weapon names, used by the Base weapon
  dropdown. Edit or add rows here to change the presets.
- `body_map.py` - draws the body-part diagram used in the Per-hit damage breakdown (an SVG string, no Streamlit needed).
- `weapon_form.py` - the Weapons section: one form per weapon (Base weapon, Damage, Accuracy, Bonus 1 and 2, automatic name),
  plus the code that turns the forms into `Weapon` objects and loads older settings files.
- `dictionary_view.py` - the Bonus dictionary tab (search and filters).
- `app_data.py`, `history_view.py` - presets and calculation history (local file plus Supabase) and the History tab.
- `torn_sim.py` - the fight simulator used for weapons with streak, stack, first-turn or extra-action bonuses (rules in its docstring).
- `weapon_bonuses.py` - the weapon bonus dictionary (all 52 bonuses from the spreadsheet) and which of them the
  calculation uses.
- `app.py` - the Streamlit UI. Attacker and Defender inputs are generated from the `*_FIELDS` lists at the top; weapon comparison is the primary page workflow.

## Changing things

- New attacker/defender stat: add a field to the dataclass in `torn_model.py`, use it in the
  model, then add one line to `PLAYER_FIELDS` / `DEFENDER_FIELDS` in `app.py`.
- Implementing a weapon bonus from the dictionary: add the effect to the model (a field on `Weapon` and its use in
  `torn_model.py`), then set that bonus's `field` in `weapon_bonuses.py`. It then appears in the Bonus dropdowns and
  `weapon_form.parse_weapons` feeds it to the model. If its percent is a chance that cannot exceed 100, add it to
  `CHANCE_BONUSES` in `weapon_form.py`.
- Damage bonuses are additive: player Damage bonus % + the weapon's Powerful %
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
- Melee weapons: set a weapon form's Type to Melee. It uses the same damage and bonus rules as a firearm but attacks once per
  turn with unlimited ammo, so RoF min, RoF max, Clip size, reloads and the fallback weapon do not apply (those cells are
  ignored). The calculation is `solve_unlimited_ammo()` in `torn_model.py`; `Weapon.weapon_type` is "Firearm" or "Melee".
- Weapon forms: choose a Base weapon (fills in rate of fire and clip size, editable under Firing details), enter Damage and Accuracy, then pick up to two bonuses and their %. The name defaults to the base weapon plus each bonus and its % (for example `ArmaLite M-15A4 Deadeye 45%`); type to rename, clear it to go back to the default. Choosing a bonus shows its row from the weapon bonus dictionary, and the full dictionary is in an expander below the forms. Only bonuses the calculation uses are in the dropdowns (everything in the dictionary except Slow, Wither, Paralyze, Disarm, Stun, Suppress and a few not yet modelled; see the CHANGELOG).
- Large stats (strength, speed, defense, dexterity, life) are text boxes that accept and show commas.
- Default stat values live in the dataclasses. The Weapons section starts with two blank forms; use Add weapon, Copy and Remove to build the list you want to compare. Historical model presets remain defined in `torn_model.py` but are not automatically loaded into the editor.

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

## Saving results permanently (Supabase)

Results are always kept in a local `.result_cache.json`, which Streamlit Community Cloud wipes when the app is
rebuilt. To keep them for good, connect a free Supabase project:

1. In Supabase open **SQL Editor**, paste the contents of `supabase_setup.sql` and run it once. It creates the
   `torn_results` table (cached results) and the `torn_store` table (presets and history) and locks both so only
   the secret key can use them. If you ran an earlier version of the file, run it again: it only adds what is missing.
2. In Streamlit Community Cloud open the app, **Settings > Secrets**, and paste (with your own values, from the
   Supabase **Project Settings > API Keys** page; use the **secret** key, never commit it to GitHub):

   ```toml
   [supabase]
   url = "https://YOUR-PROJECT.supabase.co"
   key = "sb_secret_..."
   ```
3. Reboot the app. The sidebar's **Saved results** section shows `Database: connected`. New results are pushed to
   the table and loaded back on every start. To try it on your computer, put the same lines in
   `.streamlit/secrets.toml` (it is git-ignored).

If the database cannot be reached the app keeps working from the local file and the sidebar says so.
