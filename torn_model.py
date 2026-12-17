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
    weapon_type: str = "Firearm"                 # Firearm or Melee

    def key(self) -> dict:
        """Everything that affects the result (the name does not)."""
        data = asdict(self)
        data.pop("name")
        data.pop("base_weapon")
        return data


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
class CombatResult:
    expected_turns_to_kill: float
    kill_probability: float
    ammo_depletion_percent: Optional[float]   # None if it was not computed
    hit_probability: float
    expected_damage_per_hit: float
    direct_damage_per_attack: float           # hit chance * damage per hit, ignores Bleed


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
    if weapon.weapon_type != "Melee" and player.clip_count < 1:
        raise ValueError("Clip count must be at least 1.")
    if player.strength <= 0 or player.speed <= 0:
        raise ValueError("Player strength and speed must be positive.")
    if defender.defense <= 0 or defender.dexterity <= 0:
        raise ValueError("Defender defense and dexterity must be positive.")
    weapons_to_validate = (weapon,) if weapon.weapon_type == "Melee" else (weapon, fallback)
    for w in weapons_to_validate:
        if w.weapon_type not in ("Firearm", "Melee"):
            raise ValueError(f"{w.name}: weapon type must be Firearm or Melee.")
        if w.weapon_type == "Firearm" and w.clip_size < 1:
            raise ValueError(f"{w.name}: clip size must be at least 1.")
        if w.weapon_type == "Firearm" and (w.rate_of_fire_min < 1 or w.rate_of_fire_min > w.rate_of_fire_max):
            raise ValueError(f"{w.name}: rate of fire needs 1 <= min <= max.")
        if w.weapon_damage <= 0:
            raise ValueError(f"{w.name}: weapon damage must be positive.")
    if weapon.bleed_proc_chance is not None and not 0 <= weapon.bleed_proc_chance <= 100:
        raise ValueError(f"{weapon.name}: bleed chance must be between 0 and 100.")
    if weapon.penetrate_bonus_pct is not None and weapon.penetrate_bonus_pct < 0:
        raise ValueError(f"{weapon.name}: penetrate cannot be negative.")
    for w in weapons_to_validate:
        if w.bleed_proc_chance is not None and not 0 <= w.bleed_proc_chance <= 100:
            raise ValueError(f"{w.name}: bleed chance must be between 0 and 100.")
        if w.penetrate_bonus_pct is not None and not 0 <= w.penetrate_bonus_pct <= 100:
            raise ValueError(f"{w.name}: penetrate bonus must be between 0 and 100.")
        if w.puncture_chance is not None and not 0 <= w.puncture_chance <= 100:
            raise ValueError(f"{w.name}: puncture chance must be between 0 and 100.")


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


def compute_hit_probability(player: Player, defender: Defender, weapon_accuracy: float) -> float:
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
    accuracy = weapon_accuracy + player.accuracy_bonus
    if base_hit > 50:
        hit = base_hit + ((accuracy - 50) / 50) * (100 - base_hit)
    else:
        hit = base_hit + ((accuracy - 50) / 50) * base_hit
    return min(100.0, max(0.0, hit)) / 100


def build_damage_outcomes(player: Player, defender: Defender, weapon_damage: float,
                          deadeye_damage_bonus: Optional[float],
                          expose_crit_bonus: Optional[float],
                          weapon_damage_bonus: Optional[float] = None,
                          puncture_chance: Optional[float] = None,
                          penetrate_bonus_pct: Optional[float] = None) -> list[DamageOutcome]:
    """Distinct damage values per hit; Deadeye is folded into the critical parts.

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

    combined: dict[int, float] = {}
    for body_part, probability_percent, multiplier, is_critical in BODY_PARTS:
        class_probability = crit_rate if is_critical else 1 - crit_rate
        probability = class_probability * probability_percent / 100
        armor = defender.head_armor if body_part == "head" else defender.body_armor
        penetration = min(100.0, max(0.0, player.armor_penetration_pct + (penetrate_bonus_pct or 0)))
        armor *= (1 - penetration / 100)
        damage_modifier = (player.damage_bonus_pct
                           + (weapon_damage_bonus or 0)
                           + (player.throat_damage_pct if body_part == "throat" else 0))
        # Deadeye multiplies the critical damage multiplier (head, throat, heart only).
        deadeye_multiplier = (1 + deadeye / 100) if is_critical else 1.0
        # Coverage: chance the hit lands on armor at all. Puncture: chance to ignore armor
        # completely. A hit is armored only if it is covered AND not punctured; the armor
        # that applies is then reduced by penetration. Otherwise no armor applies.
        coverage = coverage_for(defender, body_part) / 100
        armored = (1 - puncture) * min(1.0, max(0.0, coverage))
        for case_probability, case_armor in ((armored, armor), (1 - armored, 0.0)):
            if case_probability <= 1e-12:
                continue
            raw_damage = (base_damage_from_strength(strength_effective) * through
                          * (weapon_damage / 10) * multiplier * (100 - case_armor) / 100
                          * (1 + damage_modifier / 100) * deadeye_multiplier)
            damage = round(raw_damage)
            combined[damage] = combined.get(damage, 0.0) + probability * case_probability
    return [DamageOutcome(int(damage), probability)
            for damage, probability in sorted(combined.items())]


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

def solve_fallback_column(player: Player, defender: Defender, damage_outcomes,
                          fallback: Weapon, bleed_damage_outcomes=None):
    """Expected remaining turns once the ammo runs out.

    The engine swaps to the configured fallback weapon on the depleted turn
    and attacks that same turn; each further cycle has two
    reload turns and then a free re-swap, so the phase repeats forever and the
    kill is guaranteed. The cycle closes through the depleted rank (free swap
    back to a full clip); its weight is the probability of a whole clip journey
    of misses, so three fixed-point iterations converge to machine precision."""
    bleed_damage_outcomes = bleed_damage_outcomes or damage_outcomes
    bleed_tick_damage, next_bleed_state, _, state_count = build_bleed_tables(bleed_damage_outcomes)
    if fallback.weapon_type == "Melee":
        return solve_unlimited_values(player, defender, fallback, bleed_damage_outcomes)
    fallback_outcomes = build_damage_outcomes(
        player, defender, fallback.weapon_damage,
        fallback.deadeye_damage_bonus, fallback.expose_crit_bonus,
        fallback.damage_bonus_pct, fallback.puncture_chance,
        fallback.penetrate_bonus_pct)
    fallback_ammo = build_ammo_outcomes(player, fallback.rate_of_fire_min, fallback.rate_of_fire_max)
    fallback_hit = compute_hit_probability(player, defender, fallback.weapon_accuracy)
    if fallback_hit <= 0 or sum(o.damage * o.probability for o in fallback_outcomes) <= 0:
        raise ValueError(f"{fallback.name}: fallback weapon must hit and deal positive damage.")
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

    for _ in range(3):
        rank_columns = {depleted_rank: (expected_turns, averaged_turns)}
        for rank in range(depleted_rank + 1, max_rank + 1):
            clip_rounds = rank % (clip_size + 1)
            column = boundary.copy()
            if clip_rounds == 0:
                # Reload turn: clip refills, bleed ticks, nothing else.
                below_turns, _ = rank_columns[rank - 1]
                column[1:] = 1 + below_turns.reshape(-1)[tick_read_index]
            else:
                # Attack turn; fallback weapon bonuses (including Bleed) use the
                # same proc transition as the primary weapon.
                grouped_outcomes: dict[int, float] = {}
                for rounds_consumed, probability in fallback_ammo:
                    rank_below = rank - min(rounds_consumed, clip_rounds)
                    grouped_outcomes[rank_below] = grouped_outcomes.get(rank_below, 0.0) + probability
                fallback_bleed = min(1.0, max(0.0, (fallback.bleed_proc_chance or 0) / 100))
                for rank_below, probability in grouped_outcomes.items():
                    below_turns, damage_averaged_turns = rank_columns[rank_below]
                    non_proc_turns = (
                        fallback_miss * below_turns.reshape(-1)[tick_read_index]
                        + fallback_hit * (1 - fallback_bleed)
                        * damage_averaged_turns.reshape(-1)[tick_read_index])
                    proc_average = np.zeros(life + 1, dtype=np.float32)
                    if fallback_bleed > 0:
                        for outcome_index, outcome in enumerate(fallback_outcomes):
                            state = 1 + (len(damage_outcomes) + outcome_index) * BLEED_TICK_COUNT
                            proc_average += outcome.probability * _shift_down(
                                below_turns[:, state], min(outcome.damage, life))
                    proc_turns = fallback_hit * fallback_bleed * proc_average[tick_life_index]
                    column[1:] += probability * (1 + non_proc_turns + proc_turns)
            damage_averaged_column = average_over_hit_damage(column, fallback_outcomes)
            rank_columns[rank] = (column, damage_averaged_column)
            for stale_rank in list(rank_columns):
                if stale_rank < rank - max_rounds_per_turn:
                    del rank_columns[stale_rank]

        # Depleted rank: free swap back to a full clip, then attack.
        new_turns = boundary.copy()
        fallback_bleed = min(1.0, max(0.0, (fallback.bleed_proc_chance or 0) / 100))
        for rounds_consumed, probability in fallback_ammo:
            rank_below = max_rank - min(rounds_consumed, clip_size)
            below_turns, damage_averaged_turns = rank_columns[rank_below]
            non_proc_turns = (
                fallback_miss * below_turns.reshape(-1)[tick_read_index]
                + fallback_hit * (1 - fallback_bleed)
                * damage_averaged_turns.reshape(-1)[tick_read_index])
            proc_average = np.zeros(life + 1, dtype=np.float32)
            if fallback_bleed > 0:
                for outcome_index, outcome in enumerate(fallback_outcomes):
                    state = 1 + outcome_index * BLEED_TICK_COUNT
                    proc_average += outcome.probability * _shift_down(
                        below_turns[:, state], min(outcome.damage, life))
            proc_turns = fallback_hit * fallback_bleed * proc_average[tick_life_index]
            new_turns[1:] += probability * (1 + non_proc_turns + proc_turns)
        expected_turns = new_turns
        averaged_turns = average_over_hit_damage(expected_turns, fallback_outcomes)

    return expected_turns


def solve_kill_time(player: Player, defender: Defender, damage_outcomes, ammo_outcomes,
                    hit_probability_value, bleed_proc_probability, clip_size,
                    depleted_rows=None, bleed_damage_outcomes=None):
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
    bleed_damage_outcomes = bleed_damage_outcomes or damage_outcomes
    bleed_tick_damage, next_bleed_state, proc_bleed_state, state_count = \\
        build_bleed_tables(bleed_damage_outcomes)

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


def solve_unlimited_values(player: Player, defender: Defender, weapon: Weapon,
                            bleed_damage_outcomes=None) -> np.ndarray:
    """Expected remaining turns for every life/Bleed state with unlimited attacks."""
    outcomes = build_damage_outcomes(
        player, defender, weapon.weapon_damage, weapon.deadeye_damage_bonus,
        weapon.expose_crit_bonus, weapon.damage_bonus_pct,
        weapon.puncture_chance, weapon.penetrate_bonus_pct)
    bleed_damage_outcomes = bleed_damage_outcomes or outcomes
    offset = max(0, len(bleed_damage_outcomes) - len(outcomes))
    hit = compute_hit_probability(player, defender, weapon.weapon_accuracy)
    if hit <= 0:
        raise ValueError(f"{weapon.name}: this weapon never hits, so the fight never ends.")
    if sum(outcome.damage * outcome.probability for outcome in outcomes) <= 0:
        raise ValueError(f"{weapon.name}: this weapon deals no damage, so the fight never ends.")
    bleed = min(1.0, max(0.0, (weapon.bleed_proc_chance or 0) / 100))
    tick_damage, next_state, _, state_count = build_bleed_tables(bleed_damage_outcomes)
    proc_states = [1 + (offset + i) * BLEED_TICK_COUNT for i in range(len(outcomes))]
    life = defender.life
    values = np.zeros((life + 1, state_count), dtype=np.float64)
    life_axis = np.arange(life + 1, dtype=np.int32)
    for _ in range(10000):
        updated = np.zeros_like(values)
        for state in range(state_count):
            after_tick = np.maximum(0, life_axis - tick_damage[state])
            next_bleed = next_state[state]
            row = 1 + (1 - hit) * values[after_tick, next_bleed]
            if hit > 0:
                non_proc = np.zeros(life + 1, dtype=np.float64)
                proc = np.zeros(life + 1, dtype=np.float64)
                for outcome_index, outcome in enumerate(outcomes):
                    after_hit = np.maximum(0, life_axis - outcome.damage - tick_damage[state])
                    non_proc += outcome.probability * values[after_hit, next_bleed]
                    if bleed > 0:
                        proc += outcome.probability * values[after_hit, proc_states[outcome_index]]
                row += hit * ((1 - bleed) * non_proc + bleed * proc)
            updated[:, state] = row
        updated[0, :] = 0
        delta = float(np.max(np.abs(updated - values)))
        values = updated
        if delta < 1e-7:
            return values
    raise RuntimeError(f"{weapon.name}: unlimited-ammo combat solver did not converge.")


def solve_unlimited_weapon(player: Player, defender: Defender, weapon: Weapon) -> float:
    """Expected turns to kill for a melee weapon, with no reload or ammo state."""
    return float(solve_unlimited_values(player, defender, weapon)[defender.life, 0])


def build_body_part_breakdown(player: Player, defender: Defender, weapon: Weapon) -> list[dict]:
    """Return 10 location aggregates derived from the same BODY_PARTS damage rules."""
    strength = effective_stat(player.strength, player.strength_bonus_pct)
    through = damage_through(strength, effective_stat(defender.defense, defender.defense_bonus_pct))
    crit = min(1.0, max(0.0, (player.crit_rate_pct + (weapon.expose_crit_bonus or 0)) / 100))
    penetration = min(100.0, max(0.0, player.armor_penetration_pct + (weapon.penetrate_bonus_pct or 0)))
    puncture = min(1.0, max(0.0, (weapon.puncture_chance or 0) / 100))
    deadeye = weapon.deadeye_damage_bonus or 0
    grouped = {}
    hit_chance = compute_hit_probability(player, defender, weapon.weapon_accuracy)
    for part, part_pct, multiplier, is_critical in BODY_PARTS:
        key = part.replace("left ", "").replace("right ", "")
        class_probability = crit if is_critical else 1 - crit
        part_probability = hit_chance * class_probability * part_pct / 100
        armor = defender.head_armor if part == "head" else defender.body_armor
        armor *= 1 - penetration / 100
        modifier = player.damage_bonus_pct + (weapon.damage_bonus_pct or 0)
        if part == "throat":
            modifier += player.throat_damage_pct
        critical_multiplier = (1 + deadeye / 100) if is_critical else 1.0
        coverage = min(1.0, max(0.0, coverage_for(defender, part) / 100))
        armored_probability = (1 - puncture) * coverage
        raw = (base_damage_from_strength(strength) * through * (weapon.weapon_damage / 10)
               * multiplier * (1 + modifier / 100) * critical_multiplier)
        expected = (armored_probability * round(raw * (100 - armor) / 100)
                    + (1 - armored_probability) * round(raw))
        item = grouped.setdefault(key, {"part": key.title(), "hit_probability_pct": 0.0,
                                        "weighted_damage": 0.0, "damage_contribution": 0.0})
        item["hit_probability_pct"] += part_probability * 100
        item["weighted_damage"] += part_probability * expected
        item["damage_contribution"] += part_probability * expected
    rows = []
    total_contribution = sum(item["damage_contribution"] for item in grouped.values())
    for item in grouped.values():
        probability = item["hit_probability_pct"] / 100
        item["expected_damage_when_hit"] = item["weighted_damage"] / probability if probability else 0.0
        item["damage_contribution_pct"] = (
            100 * item["damage_contribution"] / total_contribution if total_contribution else 0.0)
        item.pop("weighted_damage")
        rows.append(item)
    return rows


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

    if weapon.weapon_type == "Melee":
        hit_probability_value = compute_hit_probability(player, defender, weapon.weapon_accuracy)
        if hit_probability_value <= 0:
            raise ValueError(f"{weapon.name}: this weapon never hits, so the fight never ends.")
        damage_outcomes = build_damage_outcomes(
            player, defender, weapon.weapon_damage, weapon.deadeye_damage_bonus,
            weapon.expose_crit_bonus, weapon.damage_bonus_pct,
            weapon.puncture_chance, weapon.penetrate_bonus_pct)
        expected_damage = sum(o.damage * o.probability for o in damage_outcomes)
        if expected_damage <= 0:
            raise ValueError(f"{weapon.name}: this weapon deals no damage, so the fight never ends.")
        return CombatResult(
            expected_turns_to_kill=solve_unlimited_weapon(player, defender, weapon),
            kill_probability=1.0, ammo_depletion_percent=None,
            hit_probability=hit_probability_value, expected_damage_per_hit=expected_damage,
            direct_damage_per_attack=expected_damage * hit_probability_value)

    damage_outcomes = build_damage_outcomes(
        player, defender, weapon.weapon_damage,
        weapon.deadeye_damage_bonus, weapon.expose_crit_bonus, weapon.damage_bonus_pct,
        weapon.puncture_chance, weapon.penetrate_bonus_pct)
    ammo_outcomes = build_ammo_outcomes(player, weapon.rate_of_fire_min, weapon.rate_of_fire_max)
    hit_probability_value = compute_hit_probability(player, defender, weapon.weapon_accuracy)
    expected_damage = sum(o.damage * o.probability for o in damage_outcomes)

    if hit_probability_value <= 0:
        raise ValueError(f"{weapon.name}: this weapon never hits, so the fight never ends.")
    if expected_damage <= 0:
        raise ValueError(f"{weapon.name}: this weapon deals no damage, so the fight never ends.")

    bleed_probability = (weapon.bleed_proc_chance or 0) / 100

    # Run with the fallback swap at the depleted rank: every fight kills.
    fallback_outcomes = build_damage_outcomes(
        player, defender, fallback.weapon_damage, fallback.deadeye_damage_bonus,
        fallback.expose_crit_bonus, fallback.damage_bonus_pct,
        fallback.puncture_chance, fallback.penetrate_bonus_pct)
    combined_bleed_outcomes = damage_outcomes + (
        fallback_outcomes if (fallback.bleed_proc_chance or 0) > 0 else [])
    fallback_column = solve_fallback_column(
        player, defender, damage_outcomes, fallback, combined_bleed_outcomes)
    fallback_kill_rows = np.ones((defender.life, fallback_column.shape[1]), dtype=np.float32)
    fallback_sum_rows = fallback_kill_rows + fallback_column[1:]
    expected_turns, _ = solve_kill_time(
        player, defender, damage_outcomes, ammo_outcomes, hit_probability_value,
        bleed_probability, weapon.clip_size,
        depleted_rows=(fallback_kill_rows, fallback_sum_rows),
        bleed_damage_outcomes=combined_bleed_outcomes)

    depletion_percent = None
    if compute_depletion:
        # Run with the depleted rank absorbing: the start kill probability is
        # the chance the fight never depletes.
        _, kill_without_depletion = solve_kill_time(
            player, defender, damage_outcomes, ammo_outcomes, hit_probability_value,
            bleed_probability, weapon.clip_size,
            bleed_damage_outcomes=combined_bleed_outcomes)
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
