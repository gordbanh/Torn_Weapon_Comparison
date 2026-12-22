# Changelog

All notable user-facing changes to the Torn Weapon Calculator are documented here.

## Unreleased

### More weapon bonuses
- **Melee base weapons**: a Melee form now has a Base weapon dropdown with 69 melee weapons (Axe to Yasukuni Sword). It only names the weapon (the automatic name becomes e.g. `Katana Frenzy 8%`): melee weapons have no rate of fire or clip size, and no base damage or accuracy is filled in, so you still enter those. Switching a card between Firearm and Melee remembers the base weapon you picked for each type.
- **Optional permanent storage in Supabase**: when a `[supabase]` url and key are set in Streamlit's Secrets, calculated results are also saved to a `torn_results` table (create it with `supabase_setup.sql`) and loaded on every start, so they survive app rebuilds. Without it nothing changes. Setup steps are in the README.
- **Results are saved across restarts**: calculated results are written to a local `.result_cache.json` (ignored by git) and reloaded when the app starts, so unchanged weapons are not recalculated. The sidebar's **Saved results** section downloads them as `torn_results.json`, loads such a file back in, or clears them. Results are tied to a model version (`MODEL_VERSION` in `torn_model.py`); a file from an older version is ignored.
- **Clip size** is now a field on every firearm form (next to Damage and Accuracy) instead of being tucked under Firing details.
- **Specialist** is selectable: its % is added to your Damage bonus % (like Powerful) and the weapon is limited to **a single clip**: no reloads and no spare clips (as if Clips were 1 for this weapon). When the clip runs out the fight switches to the baseline weapon, as for any weapon that runs out of ammo. Clip size itself stays editable.
- **Achilles** (feet), **Crusher** (head), **Cupid** (heart), **Throttle** (throat) and **Roshambo** (groin) multiply the damage of hits on that body part by (1 + %). They are multiplicative with everything else (Deadeye, armor, damage bonuses) and show up in the body-part view.
- **Quicken** adds its % to your Speed bonus % and **Empower** to your Strength bonus % while the weapon is used (additive with your own bonuses).
- **Sure Shot**: its % is the chance a shot is a guaranteed hit, so hit chance becomes `p + (1 - p) * chance`.
- **Berserk** adds its % to damage and lowers accuracy by half of it (accuracy points). **Grace** adds its % to accuracy points and lowers damage by half of it (additive damage %).
- **Assassinate** adds its % to the damage bonus on the first attack of the fight only. **Frenzy** multiplies damage and accuracy by (1 + %) for every successive hit and resets on a miss. **Focus** multiplies accuracy by (1 + %) for every successive miss and resets on a hit. Frenzy and Focus both scale the accuracy value (weapon accuracy + your accuracy bonus) before the hit chance formula, not the final hit chance. Both streaks are capped at 25, the longest a fight can last.
- **Cripple** and **Weaken** (their % is the chance) add a stack on a hit that does damage, up to 3, each taking 25% off the defender's Dexterity / Defense for the rest of the fight. **Eviscerate** makes the defender take (1 + %) damage after the first damaging hit, for the rest of the fight (it does not stack). Debuffs also apply to the fallback weapon.
- **Blindside** adds its % to the damage bonus (additive) while the defender is at full life; it is lost on the first hit that does damage (and Bleed ticks). **Motivation**: on a hit that does damage, its % is the chance to add a stack (max 5); each stack adds 10% to your Strength and Speed (the only stats that matter in a one-sided fight) for the rest of the fight. **Double Tap** works like Fury (a second action with its own hit and damage, no on-hit effects); on a firearm the second hit uses no extra ammo. These three are simulated.
- **Deadly**: its % is the chance a hit gets +500% damage (additive with your other damage bonuses). **Double-edged**: its % is the chance a hit does double damage; the self injury (25% of the damage dealt, never lethal) does not change the kill time, so it is not tracked. Both only change what a hit does, so they stay in the exact solver and show in the body-part view.
- **Weapon type abbreviations corrected**: CL Clubbing, HA Heavy artillery, MG Machine gun, MK Mechanical, PI Piercing, PS Pistol, RF Rifle, SG Shotgun, SL Slashing, SM Submachine gun (Pistol and Piercing were swapped before). Rage and Fury, which are listed for CL, PI and SL, are therefore melee weapons.
- **Rage** (2-8 actions) and **Fury** (2 actions) are melee only: extra actions roll their own hit and damage but trigger no Bleed, debuffs or streak changes. A firearm with Rage or Fury shows an error.
- Weapons with any of those bonuses are **simulated** (new `torn_sim.py`, 40,000 fights, fixed seed so the number is repeatable) instead of solved exactly, and the results table has a new **Method** column showing "Exact" or "Simulated ±x". The simulator uses the same turn rules as the exact solver and agrees with it to within sampling error on weapons without these bonuses; each new bonus was also checked against an independent exact calculation.
- **Fix:** the fallback-weapon part of the exact solver stopped refining after 3 passes, which under-counted turns when a fight needs several clips (Specialist, or Clips set to 1 or 2: it could be off by more than 40%). It now iterates until the values settle. With 3 clips the change is under 1% (the benchmark's expected TTK moves from 42.19 to 42.34), and exact firearm runs take roughly twice as long.
- Still dictionary only: Slow, Wither, Paralyze, Disarm (they only affect a defender who attacks back), Stun and Suppress.

### Weapon forms and bonus dictionary
- Replaced the Weapons table with **one form per weapon**: choose a **Base weapon**, enter **Damage** and **Accuracy**, then choose **Bonus 1** and/or **Bonus 2** from dropdowns and enter each bonus's **%**. The old per-bonus columns (Bleed %, Deadeye %, Expose %, Damage bonus %, Puncture %, Penetrate %) are gone; each is now a dropdown choice.
- The Bonus dropdowns list the bonuses the calculation uses today: **Bleed, Deadeye, Expose, Penetrate, Powerful, Puncture**. Powerful feeds the weapon Damage bonus % (it adds to your own Damage bonus %). Specialist is in the dictionary but not selectable yet, because its single-clip limit is not modelled.
- The **weapon name fills in automatically** as Base weapon + Bonus name + Bonus % (for example `ArmaLite M-15A4 Deadeye 45% Bleed 30%`). Type to use your own name; clear it to go back to the automatic one. Melee forms use `Melee` in place of the base weapon.
- Choosing a bonus shows **its full row from the weapon bonus dictionary** (effect, weapon types, type, description, full range, yellow, orange and red ranges) under the form, with the weapon-type abbreviations spelled out. The whole dictionary (all 52 bonuses, built from the Weapon_Bonus_Effects spreadsheet) can be browsed in the **Weapon bonus dictionary** expander below the forms.
- Each form can be **copied** (handy for comparing the same weapon with different bonuses) or **removed**, and **Add weapon** adds a new one. Rate of fire, clip size and the Firearm/Melee type are in the form too (firing details are in a collapsed section and filled from the Base weapon).
- Inline checks: a bonus chosen without a %, the same bonus twice, a chance above 100%, and a % outside the usual range for that bonus.
- Settings files saved with the old table load into the new forms. A weapon with more than two bonuses keeps the first two (in the order Bleed, Deadeye, Expose, Powerful, Puncture, Penetrate) and the Settings panel lists what was dropped.
- Bonuses not in the dropdowns yet are stored in `weapon_bonuses.py` with no calculation field, ready to switch on as they are implemented.

### Melee weapons
- Added a **Type** column to the Weapons table (Firearm or Melee; new rows default to Firearm). Melee weapons use exactly the same damage rules as firearms: damage, accuracy, Bleed, Deadeye, Expose, Damage bonus %, Puncture % and Penetrate % all apply, as do your Attacker stats and the Defender's armor.
- A melee weapon attacks once every turn and has unlimited ammo, so it has no RoF min, RoF max, Clip size, reloads or fallback weapon. Those cells are ignored on melee rows, and only Damage and Accuracy are required.
- Melee fights are solved with a dedicated exact calculation (no ammo state), which matches the firearm solver to about 1e-7 when a firearm's ammo cannot run out, and runs in well under a second.
- **Ammo depleted %** shows 0 for melee. The results table has a new **Type** column.
- The Base weapon dropdown only fills firing details on firearm rows. Switching a row from Melee back to Firearm applies its Base weapon again.
- Settings files saved before this change load as firearms.

### Benchmark weapon and body-part view
- Added a fixed **benchmark** weapon (base ArmaLite M-15A4, 70.5 damage, 59.5 accuracy, no bonuses, with the ArmaLite's rate of fire 3-5 and clip size 15). It is calculated against the same defender and settings as your weapons and shown as a blue row and a dashed line on the chart.
- **Score** is now 100 x benchmark TTK / the weapon's TTK, so the benchmark is 100 and higher is faster. The **Score against the benchmark weapon** checkbox (on by default) can switch back to scoring relative to the best weapon in the run.
- The "Fastest kill" banner and the green highlight only consider your own weapons; the benchmark can also be picked in the Per-hit damage breakdown.
- Identical weapon rows (or a row identical to the benchmark) now keep their own result rows instead of overwriting each other's names.
- Added a **Body-part view** to the Per-hit damage breakdown: an outline body diagram with a card per body part, joined to the figure by dashed leader lines, plus a table. Each card shows the chance a landed hit strikes that part, the average damage when it does, and a bar for its share of the weapon's damage per hit (the body is shaded the same way). Left and right arms, hands, legs and feet are combined into one card each. Built from the same damage cases as the TTK calculation (shares sum to 100%). Bleed is not included.
- Moved the per-hit damage formula into one shared helper in `torn_model.py` so the damage table and the body-part view cannot drift apart. Existing damage outcomes are unchanged.

### UI and usability refresh
- Consolidated Attacker and Defender inputs into two side-by-side panels under one collapsed-by-default **Fight settings** section.
- Moved the Armor Sets editor into a collapsed sidebar section; the Defender panel retains the armor-set selector.
- Made the Weapons editor the primary focus of the main page.
- Added a collapsed-by-default display toggle for the **RoF min**, **RoF max**, and **Clip size** columns. Base Weapon preset selection continues to populate these values while the columns are hidden.
- Removed the pre-populated default weapon rows. Users now start with an empty Weapons table and add the weapons they want to compare.
- Changed **Also compute ammo depletion %** to be unchecked by default.
- Updated Base Weapon preset handling to compare rows by position so preset values can be applied to multiple changed rows in a single editor update, including after dynamic row changes.
