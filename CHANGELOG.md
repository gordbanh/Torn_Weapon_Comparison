# Changelog

All notable user-facing changes to the Torn Weapon Calculator are documented here.

## Unreleased

### UI and usability refresh
- Consolidated Attacker and Defender inputs into two side-by-side panels under one collapsed-by-default **Fight settings** section.
- Moved the Armor Sets editor into a collapsed sidebar section; the Defender panel retains the armor-set selector.
- Made the Weapons editor the primary focus of the main page.
- Added a collapsed-by-default display toggle for the **RoF min**, **RoF max**, and **Clip size** columns. Base Weapon preset selection continues to populate these values while the columns are hidden.
- Removed the pre-populated default weapon rows. Users now start with an empty Weapons table and add the weapons they want to compare.
- Changed **Also compute ammo depletion %** to be unchecked by default.
- Updated Base Weapon preset handling to compare rows by position so preset values can be applied to multiple changed rows in a single editor update, including after dynamic row changes.


### Combat comparison updates
- Added a fixed Base ArmaLite M-15A4 benchmark using 70.5 damage, 59.5 accuracy, no weapon bonuses, and the base ArmaLite rate-of-fire and clip-size preset. Scores are now expressed relative to this reference rather than the best weapon in the current comparison.
- Expanded fallback weapon inputs to include the weapon bonus fields used by comparison weapons.
- Applied fallback Deadeye, Expose, damage bonus, Puncture, and Penetrate values in its damage outcome calculation.
