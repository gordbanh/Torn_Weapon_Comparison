# Torn weapon calculator

Compares weapons (Bleed / Deadeye / Expose) by expected turns to kill.

## Run

    pip install -r requirements.txt
    streamlit run app.py

## Files

- `torn_model.py` - the model. `run_combat(player, defender, weapon)` is a pure function.
  Inputs are the `Player`, `Defender` and `Weapon` dataclasses. `python torn_model.py`
  prints the default comparison table.
- `app.py` - the Streamlit UI. Sidebar inputs are generated from the `*_FIELDS` lists at the top.

## Changing things

- New attacker/defender stat: add a field to the dataclass in `torn_model.py`, use it in the
  model, then add one line to `PLAYER_FIELDS` / `DEFENDER_FIELDS` in `app.py`.
- New weapon bonus: add a field to `Weapon`, add its column to `WEAPON_COLUMNS` and the
  `column_config` in `app.py`, and read it in `parse_weapons`.
- Defaults live in the dataclasses and in `DEFAULT_WEAPONS` in `torn_model.py`.

## Notes

- Each weapon takes about 7-15 seconds (two dynamic-programming passes). Results are cached
  while the app is running, so changing one weapon only recomputes that one.
- "Also compute ammo depletion %" off roughly halves the time.
- Hosting: push the folder to GitHub and deploy on Streamlit Community Cloud (free).
