# Changelog

All notable user-facing changes to the Torn Weapon Calculator are documented here.

## Unreleased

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
