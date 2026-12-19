"""Torn City weapon comparison model (Bleed / Deadeye / Expose).

Refactored from the "Torn Weapons" notebook. Nothing in here reads module-level
tuning constants: every number comes in through three dataclasses

    Player    - the attacker's stats, bonuses, clips and ammo perks
    Defender  - the target's life, defense, dexterity and armor
    Weapon    - one weapon plus its optional Bleed / Deadeye / Expose bonus

so `run_combat(player, defender, weapon)` is a pure function that a UI, a
script or a test can call with whatever inputs it likes.

Run `python torn_model.py` to print the comparison table for the default
weapons (this should match the notebook's output).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Optional

import numpy as np

from weapon_presets import WEAPON_PRESETS


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Player:
    """The attacker."""
    strength: float = 100_000_000
    speed: float = 100_000_000
    strength_bonus_pct: float = 20       # 35 passive + 20 faction in the notebook comment
    speed_bonus_pct: float = 20
    accuracy_bonus: float = 2            # flat accuracy points added to the weapon's accuracy
    damage_bonus_pct: float = 2          # mastery + weapon exp + education + property + faction
    throat_damage_pct: float = 0         # extra damage on throat hits only
    crit_rate_pct: float = 12            # base crit rate (before Expose)
    armor_penetration_pct: float = 0     # e.g. piercing ammo
    clip_count: int = 3                  # total clips, including the loaded one
    ammo_conservation_pct: float = 0     # education + Recoil Pad etc.


@dataclass(frozen=True)
class Defender:
    """The target."""
    life: int = 11_250
    defense: float = 100_000_000
    dexterity: float = 100_000_000
    defense_bonus_pct: float = 20
    dexterity_bonus_pct: float = 20
    body_armor: float = 52               # armor on every part except the head
    head_armor: float = 40
    # Coverage per body part: the chance a hit on that part lands on armor (left/right share a value)
    head_coverage_pct: float = 100
    throat_coverage_pct: float = 100
    heart_coverage_pct: float = 100
    chest_coverage_pct: float = 100
    stomach_coverage_pct: float = 100
    groin_coverage_pct: float = 100
    arm_coverage_pct: float = 100
    hand_coverage_pct: float = 100
    leg_coverage_pct: float = 100
    foot_coverage_pct: float = 100


@dataclass(frozen=True)
class ArmorSet:
    """An armor set the defender can wear.

    Coverage is the % of a hit body part that the armor protects, modeled as the chance
    that a hit on that part lands on armor. Left and right limbs share one value."""
    name: str = "Armor set"
    body_armor: float = 0                # armor on every part except the head
    head_armor: float = 0
    head_coverage_pct: float = 100
    throat_coverage_pct: float = 100
    heart_coverage_pct: float = 100
    chest_coverage_pct: float = 100
    stomach_coverage_pct: float = 100
    groin_coverage_pct: float = 100
    arm_coverage_pct: float = 100
    hand_coverage_pct: float = 100
    leg_coverage_pct: float = 100
    foot_coverage_pct: float = 100

    def apply_to(self, defender: "Defender") -> "Defender":
        values = asdict(self)
        values.pop("name")
        return replace(defender, **values)


COVERAGE_PARTS = ["head", "throat", "heart", "chest", "stomach", "groin", "arm", "hand", "leg", "foot"]


def uniform_coverage(percent: float) -> dict:
    """{'head_coverage_pct': percent, ...} for every part, handy when defining armor sets."""
    return {f"{part}_coverage_pct": percent for part in COVERAGE_PARTS}


def coverage_for(defender: "Defender", body_part: str) -> float:
    """Coverage % of a BODY_PARTS entry ('left arm' and 'right arm' share the 'arm' value)."""
    key = body_part.replace("left ", "").replace("right ", "")
    return getattr(defender, f"{key}_coverage_pct")


@dataclass(frozen=True)
class Weapon:
    """One weapon. Leave a bonus as None when the weapon does not have it."""
    name: str = "Weapon"
    base_weapon: Optional[str] = None              # preset name, for the app's dropdown
    weapon_damage: float = 70.0
    weapon_accuracy: float = 60.0
    rate_of_fire_min: int = 3
    rate_of_fire_max: int = 5
    clip_size: int = 15
    bleed_proc_chance: Optional[float] = None      # % chance per hit to apply Bleed
    deadeye_damage_bonus: Optional[float] = None   # +% damage on head/throat/heart
    expose_crit_bonus: Optional[float] = None      # +% crit rate
    damage_bonus_pct: Optional[float] = None       # weapon bonus such as Powerful / Specialist, additive
    puncture_chance: Optional[float] = None        # % chance per hit to ignore armor completely
    penetrate_bonus_pct: Optional[float] = None    # extra armor penetration %, added to the player's
    weapon_type: str = "Firearm"                   # "Firearm" or "Melee" (melee: one attack per turn, no ammo)
    # Body-part damage bonuses (+%, multiplicative with everything else, that body part only)
    achilles_foot_pct: Optional[float] = None
    crusher_head_pct: Optional[float] = None
    cupid_heart_pct: Optional[float] = None
    throttle_throat_pct: Optional[float] = None
    roshambo_groin_pct: Optional[float] = None
    # Attacker stat bonuses while this weapon is used (+%, additive with the player's own bonus)
    quicken_speed_pct: Optional[float] = None
    empower_strength_pct: Optional[float] = None
    sure_shot_chance: Optional[float] = None       # % chance a shot is a guaranteed hit
    berserk_pct: Optional[float] = None            # +% damage, accuracy -half of it (points)
    grace_pct: Optional[float] = None              # +accuracy (points), damage -half of it (%)
    single_clip: bool = False                      # Specialist: the weapon gets one clip and never reloads
    # State-dependent bonuses (these make the fight use the simulator, see torn_sim.py)
    assassinate_pct: Optional[float] = None        # +% damage on the first attack of the fight (additive)
    focus_pct: Optional[float] = None              # x(1+%) accuracy per successive miss, lost on a hit
    frenzy_pct: Optional[float] = None             # x(1+%) damage and accuracy per successive hit, lost on a miss
    cripple_chance: Optional[float] = None         # % chance per damaging hit: defender Dexterity -25% (up to 3)
    weaken_chance: Optional[float] = None          # % chance per damaging hit: defender Defense -25% (up to 3)
    eviscerate_pct: Optional[float] = None         # defender takes +% damage once a damaging hit landed
    blindside_pct: Optional[float] = None          # +% damage (additive) while the defender is at full life
    motivation_chance: Optional[float] = None      # % chance per damaging hit: your stats +10% (up to 5 stacks)
    double_tap_chance: Optional[float] = None      # % chance of a second hit in a turn (same as Fury, no extra ammo)
    # Per-hit chance bonuses that fit the exact solver (they only change the damage of a hit)
    deadly_chance: Optional[float] = None          # % chance a hit gets +500% damage (additive)
    double_edged_chance: Optional[float] = None    # % chance a hit does double damage (self injury is not modelled)
    rage_chance: Optional[float] = None            # melee: % chance of 2-8 actions in a turn
    fury_chance: Optional[float] = None            # melee: % chance of 2 actions in a turn

    def key(self) -> dict:
        """Everything that affects the result (the name does not)."""
        data = asdict(self)
        data.pop("name")
        data.pop("base_weapon")
        return data


# Bump this whenever a change to the model can change results; saved results from another version are dropped.
MODEL_VERSION = "2026-12-19.1"

STATEFUL_FIELDS = ("assassinate_pct", "focus_pct", "frenzy_pct", "cripple_chance", "weaken_chance",
                   "eviscerate_pct", "rage_chance", "fury_chance", "blindside_pct", "motivation_chance",
                   "double_tap_chance")


def needs_simulation(weapon: "Weapon") -> bool:
    """True when the weapon has a bonus that depends on the fight so far (streaks, stacks, first turn,
    extra actions). Those fights are simulated instead of solved exactly."""
    return any(getattr(weapon, field) for field in STATEFUL_FIELDS)


FIREARM, MELEE = "Firearm", "Melee"
WEAPON_TYPES = (FIREARM, MELEE)


def is_melee(weapon: "Weapon") -> bool:
    return weapon.weapon_type == MELEE


# Armor sets offered in the app's dropdown. Edit this list to change the built-in presets
# (the app also lets you edit the table while it is running).
DEFAULT_ARMOR_SETS = [
    ArmorSet("Riot", body_armor=47.5, head_armor=37.5,
             head_coverage_pct=99.61, throat_coverage_pct=79.06, heart_coverage_pct=100, chest_coverage_pct=100, stomach_coverage_pct=100, groin_coverage_pct=100, arm_coverage_pct=100, hand_coverage_pct=100, leg_coverage_pct=100, foot_coverage_pct=100),
    ArmorSet("Assault", body_armor=48.5, head_armor=48.5,
             head_coverage_pct=66.53, throat_coverage_pct=81.16, heart_coverage_pct=100, chest_coverage_pct=100, stomach_coverage_pct=100, groin_coverage_pct=100, arm_coverage_pct=100, hand_coverage_pct=100, leg_coverage_pct=100, foot_coverage_pct=100),
    ArmorSet("Marauder", body_armor=54.5, head_armor=42.5,
             head_coverage_pct=100, throat_coverage_pct=84.72, heart_coverage_pct=100, chest_coverage_pct=100, stomach_coverage_pct=100, groin_coverage_pct=100, arm_coverage_pct=100, hand_coverage_pct=100, leg_coverage_pct=96.69, foot_coverage_pct=100),
    ArmorSet("Sentinel", body_armor=55.5, head_armor=55.5,
             head_coverage_pct=74.24, throat_coverage_pct=95.91, heart_coverage_pct=100, chest_coverage_pct=100, stomach_coverage_pct=100, groin_coverage_pct=100, arm_coverage_pct=100, hand_coverage_pct=100, leg_coverage_pct=100, foot_coverage_pct=100),
    ArmorSet("Vanguard", body_armor=50.5, head_armor=50.5,
             head_coverage_pct=39.6, throat_coverage_pct=83.53, heart_coverage_pct=100, chest_coverage_pct=100, stomach_coverage_pct=100, groin_coverage_pct=99.07, arm_coverage_pct=100, hand_coverage_pct=100, leg_coverage_pct=100, foot_coverage_pct=100),
    ArmorSet("Delta", body_armor=51.5, head_armor=51.5,
             head_coverage_pct=27.13, throat_coverage_pct=88.81, heart_coverage_pct=100, chest_coverage_pct=100, stomach_coverage_pct=100, groin_coverage_pct=100, arm_coverage_pct=100, hand_coverage_pct=100, leg_coverage_pct=100, foot_coverage_pct=100),
    ArmorSet("EOD", body_armor=57.5, head_armor=57.5,
             head_coverage_pct=100, throat_coverage_pct=100, heart_coverage_pct=100, chest_coverage_pct=100, stomach_coverage_pct=100, groin_coverage_pct=100, arm_coverage_pct=100, hand_coverage_pct=100, leg_coverage_pct=100, foot_coverage_pct=100),
    ArmorSet("Default (body 52 / head 40)", 52, 40, **uniform_coverage(100)),   # the original notebook setup
    ArmorSet("No armor", 0, 0, **uniform_coverage(0)),
]

# Baseline weapon swapped in when the main weapon runs out of ammo.
DEFAULT_FALLBACK = Weapon(
    name="ArmaLite M-15A4 (baseline)",
    weapon_damage=68, weapon_accuracy=57,
    rate_of_fire_min=3, rate_of_fire_max=5, clip_size=15,
)

# Fixed reference weapon for the app's benchmark score: a base ArmaLite M-15A4 with no bonuses.
# Its rate of fire and clip size come from the ArmaLite M-15A4 entry in the Base weapon presets,
# so the two stay in sync.
_ARMALITE_ROF_MIN, _ARMALITE_ROF_MAX, _ARMALITE_CLIP_SIZE, _ = WEAPON_PRESETS["ArmaLite M-15A4"]
BENCHMARK_WEAPON = Weapon(
    name="Benchmark: ArmaLite M-15A4",
    base_weapon="ArmaLite M-15A4",
    weapon_damage=70.5, weapon_accuracy=59.5,
    rate_of_fire_min=_ARMALITE_ROF_MIN, rate_of_fire_max=_ARMALITE_ROF_MAX,
    clip_size=_ARMALITE_CLIP_SIZE,
)

# The five weapons from the notebook.
DEFAULT_WEAPONS = [
    Weapon("Mag 7", "Mag 7", 72.84, 72.86, 2, 4, 5, bleed_proc_chance=60, expose_crit_bonus=11),
    Weapon("SIG 552 (Deadeye 98 / Expose 10)", "SIG 552", 82.71, 59.8, 4, 7, 30,
           deadeye_damage_bonus=98, expose_crit_bonus=10),
    Weapon("Benelli M4 Super", "Benelli M4 Super", 73.95, 64.99, 2, 3, 7, bleed_proc_chance=72),
    Weapon("ArmaLite M-15A4", "ArmaLite M-15A4", 82.82, 68.89, 3, 5, 15, deadeye_damage_bonus=106),
    Weapon("SIG 552 (Expose 17)", "SIG 552", 84.18, 58.62, 4, 7, 30, expose_crit_bonus=17),
]

# (name, hit probability % within its class, damage multiplier, is critical part)
BODY_PARTS = [
    ("chest",       25, 1 / 1.75, False),
    ("stomach",     20, 1 / 1.75, False),
    ("groin",        5, 1 / 1.75, False),
    ("left leg",    10, 1 / 3.5,  False),
    ("right leg",   10, 1 / 3.5,  False),
    ("left arm",     5, 1 / 3.5,  False),
    ("right arm",    5, 1 / 3.5,  False),
    ("left foot",    5, 1 / 5,    False),
    ("right foot",   5, 1 / 5,    False),
    ("left hand",    5, 1 / 5,    False),
    ("right hand",   5, 1 / 5,    False),
    ("head",        80, 1.0,      True),
    ("throat",      10, 1.0,      True),
    ("heart",       10, 1.0,      True),
]

DEADLY_BONUS_PCT = 500

# Bleed: first tick is 45% of the hit's damage, then 40%, 35% ... 5%.
BLEED_FIRST_TICK_PERCENT = 45
BLEED_TICK_DECAY_PERCENT = 5
BLEED_TICK_COUNT = 9


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------

@dataclass
class DamageOutcome:
    damage: int
    probability: float


@dataclass
class BodyPartDamage:
    """What a weapon does to one body part, from the same damage cases the simulator uses."""
    part: str                  # e.g. "left arm"
    hit_probability: float     # chance that a hit which lands strikes this part (0-1)
    expected_damage: float     # average damage of a hit on this part
    damage_share: float        # this part's share of the weapon's expected damage per hit (0-1)
    damage_min: int            # lowest damage value a hit on this part can do
    damage_max: int            # highest damage value a hit on this part can do


@dataclass
class CombatResult:
    expected_turns_to_kill: float
    kill_probability: float
    ammo_depletion_percent: Optional[float]   # None if it was not computed
    hit_probability: float
    expected_damage_per_hit: float
    direct_damage_per_attack: float           # hit chance * damage per hit, ignores Bleed
    standard_error: Optional[float] = None    # simulated fights only: +/- on expected_turns_to_kill
    method: str = "Exact"                     # "Exact" (dynamic program) or "Simulated"


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate(player: Player, defender: Defender, weapon: Weapon,
             fallback: Weapon = DEFAULT_FALLBACK) -> None:
    """Raise ValueError with a readable message if the inputs make no sense."""
    if defender.life < 1:
        raise ValueError("Defender life must be at least 1.")
    if min(defender.body_armor, defender.head_armor) < 0:
        raise ValueError("Armor values cannot be negative.")
    if any(not 0 <= getattr(defender, f"{part}_coverage_pct") <= 100 for part in COVERAGE_PARTS):
        raise ValueError("Armor coverage must be between 0 and 100.")
    if weapon.weapon_type not in WEAPON_TYPES:
        raise ValueError(f"{weapon.name}: weapon type must be Firearm or Melee.")
    if not is_melee(weapon) and player.clip_count < 1:
        raise ValueError("Clip count must be at least 1.")
    if player.strength <= 0 or player.speed <= 0:
        raise ValueError("Player strength and speed must be positive.")
    if defender.defense <= 0 or defender.dexterity <= 0:
        raise ValueError("Defender defense and dexterity must be positive.")
    # Melee weapons have no rate of fire, clip or ammo, and never use the fallback weapon.
    for w in ((weapon,) if is_melee(weapon) else (weapon, fallback)):
        if not is_melee(w):
            if w.clip_size < 1:
                raise ValueError(f"{w.name}: clip size must be at least 1.")
            if w.rate_of_fire_min < 1 or w.rate_of_fire_min > w.rate_of_fire_max:
                raise ValueError(f"{w.name}: rate of fire needs 1 <= min <= max.")
        if w.weapon_damage <= 0:
            raise ValueError(f"{w.name}: weapon damage must be positive.")
    if weapon.bleed_proc_chance is not None and not 0 <= weapon.bleed_proc_chance <= 100:
        raise ValueError(f"{weapon.name}: bleed chance must be between 0 and 100.")
    if weapon.penetrate_bonus_pct is not None and weapon.penetrate_bonus_pct < 0:
        raise ValueError(f"{weapon.name}: penetrate cannot be negative.")
    if weapon.puncture_chance is not None and not 0 <= weapon.puncture_chance <= 100:
        raise ValueError(f"{weapon.name}: puncture chance must be between 0 and 100.")
    for field in ("cripple_chance", "weaken_chance", "rage_chance", "fury_chance", "motivation_chance",
                  "double_tap_chance", "deadly_chance", "double_edged_chance"):
        if getattr(weapon, field) is not None and not 0 <= getattr(weapon, field) <= 100:
            raise ValueError(f"{weapon.name}: {field.split('_')[0]} chance must be between 0 and 100.")
    if (weapon.rage_chance or weapon.fury_chance) and not is_melee(weapon):
        raise ValueError(f"{weapon.name}: Rage and Fury work on melee weapons only.")
    if weapon.sure_shot_chance is not None and not 0 <= weapon.sure_shot_chance <= 100:
        raise ValueError(f"{weapon.name}: Sure Shot chance must be between 0 and 100.")
    for field in (*PART_BONUS_FIELDS.values(), "quicken_speed_pct", "empower_strength_pct",
                  "berserk_pct", "grace_pct", "assassinate_pct", "focus_pct", "frenzy_pct",
                  "eviscerate_pct", "blindside_pct"):
        if (getattr(weapon, field) or 0) < 0:
            raise ValueError(f"{weapon.name}: {field.split('_')[0]} cannot be negative.")


# ---------------------------------------------------------------------------
# Hit and damage calculations
# ---------------------------------------------------------------------------

def effective_stat(base_stat, bonus_percent):
    return base_stat * (1 + bonus_percent / 100)


def base_damage_from_strength(strength_effective):
    x = np.log10(strength_effective / 10)
    return 7 * x ** 2 + 27 * x + 30


def damage_through(attacker_strength_effective, defender_defense_effective):
    """Fraction of base damage left after defense mitigation."""
    ratio = defender_defense_effective / attacker_strength_effective
    if ratio >= 14:
        mitigation = 100.0
    elif ratio >= 1:
        mitigation = 50 + 50 * np.log(ratio) / np.log(14)
    elif ratio > 1 / 32:
        mitigation = 50 + 50 * np.log(ratio) / np.log(32)
    else:
        mitigation = 0.0
    return (100 - mitigation) / 100


def compute_hit_probability(player: Player, defender: Defender, weapon_accuracy: float,
                            accuracy_multiplier: float = 1.0) -> float:
    ratio = (effective_stat(player.speed, player.speed_bonus_pct)
             / effective_stat(defender.dexterity, defender.dexterity_bonus_pct))
    if ratio >= 64:
        base_hit = 100.0
    elif ratio >= 1:
        base_hit = 100 - 50 / 7 * (8 * np.sqrt(1 / ratio) - 1)
    elif ratio > 1 / 64:
        base_hit = 50 / 7 * (8 * np.sqrt(ratio) - 1)
    else:
        base_hit = 0.0
    accuracy = (weapon_accuracy + player.accuracy_bonus) * accuracy_multiplier
    if base_hit > 50:
        hit = base_hit + ((accuracy - 50) / 50) * (100 - base_hit)
    else:
        hit = base_hit + ((accuracy - 50) / 50) * base_hit
    return min(100.0, max(0.0, hit)) / 100


# Which body parts each part-damage bonus applies to (left/right variants share a bonus).
PART_BONUS_FIELDS = {
    "foot": "achilles_foot_pct", "head": "crusher_head_pct", "heart": "cupid_heart_pct",
    "throat": "throttle_throat_pct", "groin": "roshambo_groin_pct",
}


def part_bonuses(weapon: "Weapon") -> dict:
    """{'foot': 50.0, ...} for the part-damage bonuses the weapon has."""
    return {part: getattr(weapon, field) for part, field in PART_BONUS_FIELDS.items()
            if getattr(weapon, field)}


def weapon_effects(player: Player, weapon: "Weapon"):
    """Fold the weapon's stat-type bonuses into the attacker.

    Returns (player while using this weapon, weapon accuracy, weapon damage modifier %).
    Quicken / Empower add to the player's speed / strength bonus %. Berserk: +x% damage and -x/2
    accuracy points. Grace: +x accuracy points and -x/2 % damage (all additive). Specialist (single_clip)
    limits the weapon to one clip."""
    quicken, empower = weapon.quicken_speed_pct or 0, weapon.empower_strength_pct or 0
    berserk, grace = weapon.berserk_pct or 0, weapon.grace_pct or 0
    changes = {}
    if quicken:
        changes["speed_bonus_pct"] = player.speed_bonus_pct + quicken
    if empower:
        changes["strength_bonus_pct"] = player.strength_bonus_pct + empower
    if weapon.single_clip and not is_melee(weapon):
        changes["clip_count"] = 1
    attacker = replace(player, **changes) if changes else player
    accuracy = weapon.weapon_accuracy - berserk / 2 + grace
    damage_modifier = (weapon.damage_bonus_pct or 0) + berserk - grace / 2
    return attacker, accuracy, damage_modifier


def weapon_hit_probability(player: Player, defender: Defender, weapon: "Weapon") -> float:
    """Chance an attack hits, including the weapon's stat bonuses and Sure Shot."""
    attacker, accuracy, _ = weapon_effects(player, weapon)
    hit = compute_hit_probability(attacker, defender, accuracy)
    sure = min(1.0, max(0.0, (weapon.sure_shot_chance or 0) / 100))
    return hit + (1 - hit) * sure


def weapon_damage_outcomes(player: Player, defender: Defender, weapon: "Weapon") -> list:
    attacker, _accuracy, damage_modifier = weapon_effects(player, weapon)
    return build_damage_outcomes(
        attacker, defender, weapon.weapon_damage, weapon.deadeye_damage_bonus, weapon.expose_crit_bonus,
        damage_modifier, weapon.puncture_chance, weapon.penetrate_bonus_pct, part_bonuses(weapon), 1.0,
        weapon.deadly_chance, weapon.double_edged_chance)


def _damage_cases(player: Player, defender: Defender, weapon_damage: float,
                  deadeye_damage_bonus: Optional[float],
                  expose_crit_bonus: Optional[float],
                  weapon_damage_bonus: Optional[float] = None,
                  puncture_chance: Optional[float] = None,
                  penetrate_bonus_pct: Optional[float] = None,
                  part_bonus_pct: Optional[dict] = None,
                  extra_multiplier: float = 1.0,
                  deadly_chance: Optional[float] = None,
                  double_edged_chance: Optional[float] = None):
    """For each body part, yield (body part, chance a landed hit strikes it, damage cases).

    `damage cases` is a list of (probability within that part, rounded damage): one case when the part
    is always armored or always unarmored, two when armor coverage or Puncture make some hits ignore
    armor. This is the only place the per-hit damage formula lives; build_damage_outcomes and
    body_part_breakdown both read it, so they cannot disagree.

    Damage bonuses are additive with each other: player bonus + weapon bonus (Powerful etc.)
    + throat bonus (throat only). Deadeye is separate and multiplicative: it multiplies the
    critical damage multiplier, so head/throat/heart hits get x(1 + Deadeye/100) on top.

    puncture_chance (%) is a per-hit chance to ignore armor entirely; it is separate
    from the player's armor penetration %, which removes a share of armor on every hit.
    penetrate_bonus_pct (the weapon's Penetrate) adds to that armor penetration %, capped at 100."""
    strength_effective = effective_stat(player.strength, player.strength_bonus_pct)
    defense_effective = effective_stat(defender.defense, defender.defense_bonus_pct)
    through = damage_through(strength_effective, defense_effective)
    crit_rate = (player.crit_rate_pct + (expose_crit_bonus or 0)) / 100
    crit_rate = min(1.0, max(0.0, crit_rate))
    deadeye = deadeye_damage_bonus or 0
    puncture = min(1.0, max(0.0, (puncture_chance or 0) / 100))

    for body_part, probability_percent, multiplier, is_critical in BODY_PARTS:
        class_probability = crit_rate if is_critical else 1 - crit_rate
        part_probability = class_probability * probability_percent / 100
        armor = defender.head_armor if body_part == "head" else defender.body_armor
        penetration = min(100.0, max(0.0, player.armor_penetration_pct + (penetrate_bonus_pct or 0)))
        armor *= (1 - penetration / 100)
        damage_modifier = (player.damage_bonus_pct
                           + (weapon_damage_bonus or 0)
                           + (player.throat_damage_pct if body_part == "throat" else 0))
        # Deadeye multiplies the critical damage multiplier (head, throat, heart only).
        deadeye_multiplier = (1 + deadeye / 100) if is_critical else 1.0
        # Achilles / Crusher / Cupid / Throttle / Roshambo: multiplicative, that body part only.
        part_key = body_part.replace("left ", "").replace("right ", "")
        part_multiplier = 1 + ((part_bonus_pct or {}).get(part_key) or 0) / 100
        # Coverage: chance the hit lands on armor at all. Puncture: chance to ignore armor
        # completely. A hit is armored only if it is covered AND not punctured; the armor
        # that applies is then reduced by penetration. Otherwise no armor applies.
        coverage = coverage_for(defender, body_part) / 100
        armored = (1 - puncture) * min(1.0, max(0.0, coverage))
        cases = []
        # Per-hit random bonuses: Deadly (+500% damage, additive with the other damage bonuses) and
        # Double-edged (x2 damage). They are independent, so each armor case splits into up to four.
        deadly = min(1.0, max(0.0, (deadly_chance or 0) / 100))
        double_edged = min(1.0, max(0.0, (double_edged_chance or 0) / 100))
        for case_probability, case_armor in ((armored, armor), (1 - armored, 0.0)):
            if case_probability <= 1e-12:
                continue
            for deadly_on, deadly_probability in ((True, deadly), (False, 1 - deadly)):
                for edged_on, edged_probability in ((True, double_edged), (False, 1 - double_edged)):
                    split_probability = case_probability * deadly_probability * edged_probability
                    if split_probability <= 1e-12:
                        continue
                    modifier = damage_modifier + (DEADLY_BONUS_PCT if deadly_on else 0)
                    raw_damage = (base_damage_from_strength(strength_effective) * through
                                  * (weapon_damage / 10) * multiplier * (100 - case_armor) / 100
                                  * (1 + modifier / 100) * deadeye_multiplier * part_multiplier
                                  * extra_multiplier * (2.0 if edged_on else 1.0))
                    cases.append((split_probability, round(raw_damage)))
        yield body_part, part_probability, cases


def build_damage_outcomes(player: Player, defender: Defender, weapon_damage: float,
                          deadeye_damage_bonus: Optional[float],
                          expose_crit_bonus: Optional[float],
                          weapon_damage_bonus: Optional[float] = None,
                          puncture_chance: Optional[float] = None,
                          penetrate_bonus_pct: Optional[float] = None,
                          part_bonus_pct: Optional[dict] = None,
                          extra_multiplier: float = 1.0,
                          deadly_chance: Optional[float] = None,
                          double_edged_chance: Optional[float] = None) -> list[DamageOutcome]:
    """Distinct damage values per hit and how likely each is (see _damage_cases for the rules)."""
    combined: dict[int, float] = {}
    for _part, part_probability, cases in _damage_cases(
            player, defender, weapon_damage, deadeye_damage_bonus, expose_crit_bonus,
            weapon_damage_bonus, puncture_chance, penetrate_bonus_pct, part_bonus_pct, extra_multiplier,
            deadly_chance, double_edged_chance):
        for case_probability, damage in cases:
            combined[damage] = combined.get(damage, 0.0) + part_probability * case_probability
    return [DamageOutcome(int(damage), probability)
            for damage, probability in sorted(combined.items())]


def body_part_breakdown(player: Player, defender: Defender, weapon: Weapon) -> list[BodyPartDamage]:
    """Per-body-part hit chance, average damage and damage share for one weapon.

    Built from the same damage cases as build_damage_outcomes, so the shares add up to 100% and the
    weighted average of `expected_damage` equals the weapon's expected damage per hit. Bleed is not
    included (it is a separate effect over later turns). Parts are returned in BODY_PARTS order."""
    rows = []
    attacker, _accuracy, damage_modifier = weapon_effects(player, weapon)
    for part, part_probability, cases in _damage_cases(
            attacker, defender, weapon.weapon_damage, weapon.deadeye_damage_bonus,
            weapon.expose_crit_bonus, damage_modifier, weapon.puncture_chance,
            weapon.penetrate_bonus_pct, part_bonuses(weapon), 1.0,
            weapon.deadly_chance, weapon.double_edged_chance):
        expected = sum(probability * damage for probability, damage in cases)
        damages = [damage for _probability, damage in cases]
        rows.append((part, part_probability, expected, min(damages), max(damages)))
    total = sum(probability * expected for _part, probability, expected, _lo, _hi in rows)
    return [BodyPartDamage(
                part=part, hit_probability=probability, expected_damage=expected,
                damage_share=(probability * expected / total) if total > 0 else 0.0,
                damage_min=int(low), damage_max=int(high))
            for part, probability, expected, low, high in rows]


# ---------------------------------------------------------------------------
# Ammunition, bleed, and state transitions
# ---------------------------------------------------------------------------

def build_ammo_outcomes(player: Player, rate_of_fire_min: int, rate_of_fire_max: int):
    """Rounds consumed per attack: uniform draw, conservation, stochastic rounding, at least 1."""
    outcomes: dict[int, float] = {}
    spread = rate_of_fire_max - rate_of_fire_min + 1
    for base_rounds in range(rate_of_fire_min, rate_of_fire_max + 1):
        raw = base_rounds * (1 - player.ammo_conservation_pct / 100)
        floor_rounds = int(raw)
        fraction = raw - floor_rounds
        if fraction > 0:
            outcomes[floor_rounds + 1] = outcomes.get(floor_rounds + 1, 0.0) + fraction / spread
            outcomes[floor_rounds] = outcomes.get(floor_rounds, 0.0) + (1 - fraction) / spread
        else:
            outcomes[floor_rounds] = outcomes.get(floor_rounds, 0.0) + 1 / spread
    # Fold the "at least 1 round" rule in (0 rounds and 1 round both become 1).
    folded: dict[int, float] = {}
    for rounds, probability in outcomes.items():
        folded[max(1, rounds)] = folded.get(max(1, rounds), 0.0) + probability
    return sorted(folded.items())


def build_bleed_tables(damage_outcomes):
    """State 0 = no bleed; otherwise (outcome index, next tick).  Ticks land
    at the end of the following turns: tick 0 (45%) is the first, one turn
    after the proc, then 40%..5%."""
    state_count = 1 + len(damage_outcomes) * BLEED_TICK_COUNT

    def state_index(outcome_index, next_tick):
        return 1 + outcome_index * BLEED_TICK_COUNT + next_tick

    bleed_tick_damage = np.zeros(state_count, dtype=np.int32)
    next_bleed_state = np.zeros(state_count, dtype=np.int32)
    proc_bleed_state = np.zeros(len(damage_outcomes), dtype=np.int32)

    for outcome_index, outcome in enumerate(damage_outcomes):
        proc_bleed_state[outcome_index] = state_index(outcome_index, 0)
        for next_tick in range(BLEED_TICK_COUNT):
            index = state_index(outcome_index, next_tick)
            percent = BLEED_FIRST_TICK_PERCENT - BLEED_TICK_DECAY_PERCENT * next_tick
            bleed_tick_damage[index] = round(outcome.damage * percent / 100)
            next_bleed_state[index] = (
                state_index(outcome_index, next_tick + 1)
                if next_tick < BLEED_TICK_COUNT - 1 else 0)
    return bleed_tick_damage, next_bleed_state, proc_bleed_state, state_count


def average_over_hit_damage(column, damage_outcomes):
    """average[life] = sum_d probability(d) * column[max(0, life - d)].

    Rows below life 0 read the boundary row (defender already dead)."""
    average = np.zeros_like(column)
    for outcome in damage_outcomes:
        shift = min(outcome.damage, column.shape[0] - 1)
        if shift <= 0:
            average += outcome.probability * column
            continue
        top_rows = np.broadcast_to(column[0:1, :], (shift, column.shape[1]))
        shifted = np.concatenate([top_rows, column[:-shift]], axis=0)
        average += outcome.probability * shifted
    return average


def _shift_down(vector, shift):
    """vector[max(0, life - shift)] for every life (1-D version)."""
    if shift <= 0:
        return vector
    return np.concatenate([np.full(shift, vector[0], dtype=np.float32), vector[:-shift]])


# ---------------------------------------------------------------------------
# Dynamic program
# ---------------------------------------------------------------------------

FALLBACK_MAX_PASSES = 200
FALLBACK_TOLERANCE = 1e-4


def solve_fallback_column(player: Player, defender: Defender, damage_outcomes,
                          fallback: Weapon):
    """Expected remaining turns once the ammo runs out.

    The engine swaps to the baseline fallback weapon (no Bleed/Deadeye/Expose) on
    the depleted turn and attacks that same turn; each further cycle has two
    reload turns and then a free re-swap, so the phase repeats forever and the
    kill is guaranteed. The cycle closes through the depleted rank (free swap
    back to a full clip); its weight is the probability of a whole clip journey
    of misses, so three fixed-point iterations converge to machine precision."""
    bleed_tick_damage, next_bleed_state, _, state_count = build_bleed_tables(damage_outcomes)
    fallback_outcomes = build_damage_outcomes(player, defender, fallback.weapon_damage, None, None)
    fallback_ammo = build_ammo_outcomes(player, fallback.rate_of_fire_min, fallback.rate_of_fire_max)
    fallback_hit = compute_hit_probability(player, defender, fallback.weapon_accuracy)
    fallback_miss = 1 - fallback_hit
    clip_size = fallback.clip_size
    max_rank = clip_size + player.clip_count * (clip_size + 1)
    depleted_rank = clip_size + 1
    life = defender.life

    max_rounds_per_turn = max(rounds for rounds, _ in fallback_ammo)
    life_axis = np.arange(1, life + 1, dtype=np.int32).reshape(-1, 1)
    tick_read_index = (np.maximum(0, life_axis - bleed_tick_damage[np.newaxis, :])
                       * state_count + next_bleed_state[np.newaxis, :])

    boundary = np.zeros((life + 1, state_count), dtype=np.float32)
    boundary[0, :] = 0.0    # life <= 0: defender dead, no turns left

    # The depleted rank's column is the fixed point of the free-swap cycle.
    expected_turns = boundary.copy()
    averaged_turns = np.zeros_like(boundary)

    # Each pass lets the cycle repeat one more time, so iterate until the values stop changing. With few
    # clips (for example a Specialist weapon, or Clips = 1) a fight needs many cycles and three passes
    # are not enough; with 3 clips it converges in a handful.
    for _ in range(FALLBACK_MAX_PASSES):
        previous_turns = expected_turns
        rank_columns = {depleted_rank: (expected_turns, averaged_turns)}
        for rank in range(depleted_rank + 1, max_rank + 1):
            clip_rounds = rank % (clip_size + 1)
            column = boundary.copy()
            if clip_rounds == 0:
                # Reload turn: clip refills, bleed ticks, nothing else.
                below_turns, _ = rank_columns[rank - 1]
                column[1:] = 1 + below_turns.reshape(-1)[tick_read_index]
            else:
                # Attack turn; no bleed procs on the fallback weapon.
                grouped_outcomes: dict[int, float] = {}
                for rounds_consumed, probability in fallback_ammo:
                    rank_below = rank - min(rounds_consumed, clip_rounds)
                    grouped_outcomes[rank_below] = grouped_outcomes.get(rank_below, 0.0) + probability
                for rank_below, probability in grouped_outcomes.items():
                    below_turns, damage_averaged_turns = rank_columns[rank_below]
                    non_proc_turns = (
                        fallback_miss * below_turns.reshape(-1)[tick_read_index]
                        + fallback_hit * damage_averaged_turns.reshape(-1)[tick_read_index])
                    column[1:] += probability * (1 + non_proc_turns)
            damage_averaged_column = average_over_hit_damage(column, fallback_outcomes)
            rank_columns[rank] = (column, damage_averaged_column)
            for stale_rank in list(rank_columns):
                if stale_rank < rank - max_rounds_per_turn:
                    del rank_columns[stale_rank]

        # Depleted rank: free swap back to a full clip, then attack.
        new_turns = boundary.copy()
        for rounds_consumed, probability in fallback_ammo:
            rank_below = max_rank - min(rounds_consumed, clip_size)
            below_turns, damage_averaged_turns = rank_columns[rank_below]
            non_proc_turns = (
                fallback_miss * below_turns.reshape(-1)[tick_read_index]
                + fallback_hit * damage_averaged_turns.reshape(-1)[tick_read_index])
            new_turns[1:] += probability * (1 + non_proc_turns)
        expected_turns = new_turns
        averaged_turns = average_over_hit_damage(expected_turns, fallback_outcomes)
        if float(np.max(np.abs(expected_turns - previous_turns))) < FALLBACK_TOLERANCE:
            break

    return expected_turns


def solve_kill_time(player: Player, defender: Defender, damage_outcomes, ammo_outcomes,
                    hit_probability_value, bleed_proc_probability, clip_size,
                    depleted_rows=None):
    """Exact DP over (defender life, rank, bleed state).

    rank = clip_rounds + clips_left * (clip_size + 1); every turn lowers it by
    at least 1, so one pass over ranks ascending computes everything.
    clips_left counts total clips including the loaded one; a reload needs
    clips_left > 1 (a spare) and consumes one. Carries two values per state:
    kill_probability (chance the defender dies before the attacker runs dry)
    and turns_sum = kill_probability + E[turns * 1_kill];
    E[turns | kill] = turns_sum / kill_probability - 1.

    depleted_rows optionally gives the out-of-ammo rank its continuation
    values (the fallback swap); without it the rank absorbs, and
    1 - kill_probability at the start is the ammo depletion percent."""
    life = defender.life
    bleed_tick_damage, next_bleed_state, proc_bleed_state, state_count = \
        build_bleed_tables(damage_outcomes)

    max_rounds_per_turn = max(rounds for rounds, _ in ammo_outcomes)
    max_rank = clip_size + player.clip_count * (clip_size + 1)

    # Gather indices depend only on the bleed tables.
    life_axis = np.arange(1, life + 1, dtype=np.int32).reshape(-1, 1)
    tick_read_index = (np.maximum(0, life_axis - bleed_tick_damage[np.newaxis, :])
                       * state_count + next_bleed_state[np.newaxis, :])
    tick_life_index = np.maximum(0, life_axis - bleed_tick_damage[np.newaxis, :])

    # rank -> (kill probability, turns sum, and each averaged over one hit's
    # damage); only the last max_rounds_per_turn ranks are read again.
    boundary = np.zeros((life + 1, state_count), dtype=np.float32)
    boundary[0, :] = 1.0    # life <= 0: defender dead
    rank_columns = {
        0: (boundary.copy(), boundary.copy(), np.zeros_like(boundary), np.zeros_like(boundary)),
    }

    for rank in range(1, max_rank + 1):
        clip_rounds = rank % (clip_size + 1)
        clips_left = rank // (clip_size + 1)

        kill_probability = boundary.copy()
        turns_sum = boundary.copy()

        if clip_rounds == 0 and clips_left > 1:
            # Reload turn: clip refills, bleed ticks, nothing else.
            below_kill, below_sum, _, _ = rank_columns[rank - 1]
            gathered_kill = below_kill.reshape(-1)[tick_read_index]
            gathered_sum = below_sum.reshape(-1)[tick_read_index]
            kill_probability[1:] = gathered_kill
            turns_sum[1:] = gathered_kill + gathered_sum
        elif clip_rounds == 0 and depleted_rows is not None:
            # Out of ammo: fallback swap and attack on this very turn.
            kill_probability[1:] = depleted_rows[0]
            turns_sum[1:] = depleted_rows[1]
        elif clip_rounds == 0:
            # Out of ammo: the column stays at its initial zeros.
            pass
        else:
            # Attack turn; ammo outcomes landing on the same rank are grouped.
            grouped_outcomes: dict[int, float] = {}
            for rounds_consumed, probability in ammo_outcomes:
                rank_below = rank - min(rounds_consumed, clip_rounds)
                grouped_outcomes[rank_below] = grouped_outcomes.get(rank_below, 0.0) + probability

            for rank_below, probability in grouped_outcomes.items():
                below_kill, below_sum, damage_averaged_kill, damage_averaged_sum = \
                    rank_columns[rank_below]

                # Miss or non-proc hit.
                non_proc_kill = (
                    (1 - hit_probability_value) * below_kill.reshape(-1)[tick_read_index]
                    + hit_probability_value * (1 - bleed_proc_probability)
                    * damage_averaged_kill.reshape(-1)[tick_read_index])
                non_proc_sum = (
                    (1 - hit_probability_value) * below_sum.reshape(-1)[tick_read_index]
                    + hit_probability_value * (1 - bleed_proc_probability)
                    * damage_averaged_sum.reshape(-1)[tick_read_index])

                # Bleed proc: the old bleed's tick lands now, the new bleed
                # (new damage, tick 0) starts ticking next turn.
                proc_average_kill = np.zeros(life + 1, dtype=np.float32)
                proc_average_sum = np.zeros(life + 1, dtype=np.float32)
                if bleed_proc_probability > 0:
                    for outcome_index, outcome in enumerate(damage_outcomes):
                        state = proc_bleed_state[outcome_index]
                        shift = min(outcome.damage, life)
                        proc_average_kill += outcome.probability * _shift_down(
                            below_kill[:, state], shift)
                        proc_average_sum += outcome.probability * _shift_down(
                            below_sum[:, state], shift)
                proc_kill = (hit_probability_value * bleed_proc_probability
                             * proc_average_kill[tick_life_index])
                proc_sum = (hit_probability_value * bleed_proc_probability
                            * proc_average_sum[tick_life_index])

                kill_row = non_proc_kill + proc_kill
                turns_row = kill_row + non_proc_sum + proc_sum
                kill_probability[1:] += probability * kill_row
                turns_sum[1:] += probability * turns_row

        damage_averaged_kill = average_over_hit_damage(kill_probability, damage_outcomes)
        damage_averaged_sum = average_over_hit_damage(turns_sum, damage_outcomes)

        rank_columns[rank] = (kill_probability, turns_sum, damage_averaged_kill, damage_averaged_sum)
        for stale_rank in list(rank_columns):
            if stale_rank < rank - max_rounds_per_turn:
                del rank_columns[stale_rank]

    start_kill = float(rank_columns[max_rank][0][life, 0])
    start_turns_sum = float(rank_columns[max_rank][1][life, 0])
    if start_kill <= 0:
        return float("inf"), 0.0
    expected_turns = start_turns_sum / start_kill - 1.0
    return expected_turns, start_kill


def solve_unlimited_ammo(damage_outcomes, life: int, hit_probability_value: float,
                         bleed_proc_probability: float) -> float:
    """Expected turns to kill with a weapon that never runs out of ammo (melee).

    Same turn rules as solve_kill_time (one attack per turn, hit or miss, Bleed ticks landing the turn
    after a proc, a new proc replacing the old Bleed), but with no clip, reload or ammo state: the
    state is just (defender life, Bleed state). Lives are solved in increasing order. The only
    dependencies within one life (a miss while no Bleed is ticking, or a zero-damage hit) are folded
    into a small matrix that is inverted once, so the result is exact."""
    tick_damage, next_state, proc_state, state_count = build_bleed_tables(damage_outcomes)
    damages = np.array([o.damage for o in damage_outcomes], dtype=np.int64)
    probabilities = np.array([o.probability for o in damage_outcomes], dtype=np.float64)
    hit, proc = hit_probability_value, bleed_proc_probability

    zero_probability = float(probabilities[damages <= 0].sum())
    same_life = np.zeros((state_count, state_count))
    for state in range(state_count):
        if tick_damage[state] != 0:
            continue
        same_life[state, next_state[state]] += (1 - hit) + hit * (1 - proc) * zero_probability
        for index in np.flatnonzero(damages <= 0):
            same_life[state, proc_state[index]] += hit * proc * probabilities[index]
    inverse = np.linalg.inv(np.eye(state_count) - same_life)

    expected = np.zeros((life + 1, state_count))    # expected[l, s]: turns left at life l, Bleed state s
    averaged = np.zeros((life + 1, state_count))    # averaged[x, s] = sum_d P(d) * expected[max(0, x - d), s]
    for current in range(1, life + 1):
        after_tick = np.maximum(0, current - tick_damage)
        # Rows at `current` are still zero here, so reads of the current life contribute nothing and
        # the matrix above supplies them. That also makes this the d >= 1 part of averaged[current].
        averaged[current] = probabilities @ expected[np.maximum(0, current - damages)]
        total = ((1 - hit) * expected[after_tick, next_state]
                 + hit * (1 - proc) * averaged[after_tick, next_state])
        if proc > 0:
            below = np.maximum(0, after_tick[np.newaxis, :] - damages[:, np.newaxis])
            total += hit * proc * (probabilities @ expected[below, proc_state[:, np.newaxis]])
        expected[current] = inverse @ (1.0 + total)
        averaged[current] += zero_probability * expected[current]
    return float(expected[life, 0])


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def run_combat(player: Player, defender: Defender, weapon: Weapon,
               fallback: Weapon = DEFAULT_FALLBACK,
               compute_depletion: bool = True) -> CombatResult:
    """Expected turns to kill `defender` with `weapon`.

    compute_depletion=False skips the second DP pass that estimates the chance
    the ammo runs out; it roughly halves the run time."""
    validate(player, defender, weapon, fallback)

    damage_outcomes = weapon_damage_outcomes(player, defender, weapon)
    hit_probability_value = weapon_hit_probability(player, defender, weapon)
    attacker, _accuracy, _modifier = weapon_effects(player, weapon)
    expected_damage = sum(o.damage * o.probability for o in damage_outcomes)

    if hit_probability_value <= 0:
        raise ValueError(f"{weapon.name}: this weapon never hits, so the fight never ends.")
    if expected_damage <= 0:
        raise ValueError(f"{weapon.name}: this weapon deals no damage, so the fight never ends.")

    bleed_probability = (weapon.bleed_proc_chance or 0) / 100

    if needs_simulation(weapon):
        import torn_sim
        mean, error, depletion = torn_sim.simulate_kill_time(player, defender, weapon, fallback)
        return CombatResult(
            expected_turns_to_kill=mean, kill_probability=1.0,
            ammo_depletion_percent=depletion if compute_depletion else None,
            hit_probability=hit_probability_value, expected_damage_per_hit=expected_damage,
            direct_damage_per_attack=expected_damage * hit_probability_value,
            standard_error=error, method="Simulated")

    if is_melee(weapon):
        # No ammo, no reload, no fallback: the weapon attacks every turn until the defender is down.
        return CombatResult(
            expected_turns_to_kill=solve_unlimited_ammo(
                damage_outcomes, defender.life, hit_probability_value, bleed_probability),
            kill_probability=1.0,
            ammo_depletion_percent=0.0 if compute_depletion else None,
            hit_probability=hit_probability_value,
            expected_damage_per_hit=expected_damage,
            direct_damage_per_attack=expected_damage * hit_probability_value,
        )

    ammo_outcomes = build_ammo_outcomes(attacker, weapon.rate_of_fire_min, weapon.rate_of_fire_max)

    # Run with the fallback swap at the depleted rank: every fight kills.
    fallback_column = solve_fallback_column(player, defender, damage_outcomes, fallback)
    fallback_kill_rows = np.ones((defender.life, fallback_column.shape[1]), dtype=np.float32)
    fallback_sum_rows = fallback_kill_rows + fallback_column[1:]
    expected_turns, _ = solve_kill_time(
        attacker, defender, damage_outcomes, ammo_outcomes, hit_probability_value,
        bleed_probability, weapon.clip_size,
        depleted_rows=(fallback_kill_rows, fallback_sum_rows))

    depletion_percent = None
    if compute_depletion:
        # Run with the depleted rank absorbing: the start kill probability is
        # the chance the fight never depletes.
        _, kill_without_depletion = solve_kill_time(
            attacker, defender, damage_outcomes, ammo_outcomes, hit_probability_value,
            bleed_probability, weapon.clip_size)
        depletion_percent = (1.0 - kill_without_depletion) * 100.0

    return CombatResult(
        expected_turns_to_kill=expected_turns,
        kill_probability=1.0,
        ammo_depletion_percent=depletion_percent,
        hit_probability=hit_probability_value,
        expected_damage_per_hit=expected_damage,
        direct_damage_per_attack=expected_damage * hit_probability_value,
    )


def run_combat_from_dicts(args: tuple) -> dict:
    """Picklable wrapper (plain dicts in, plain dict out) for caching and multiprocessing."""
    player_d, defender_d, weapon_d, fallback_d, compute_depletion = args
    result = run_combat(Player(**player_d), Defender(**defender_d),
                        Weapon(**weapon_d), Weapon(**fallback_d), compute_depletion)
    return asdict(result)


if __name__ == "__main__":
    player, defender = Player(), Defender()
    print(f'{"Weapon":<36} {"Expected TTK":>13} {"Ammo depleted %":>16}')
    for weapon in DEFAULT_WEAPONS:
        result = run_combat(player, defender, weapon)
        print(f"{weapon.name:<36} {result.expected_turns_to_kill:>13.2f} "
              f"{result.ammo_depletion_percent:>15.2f}%")
