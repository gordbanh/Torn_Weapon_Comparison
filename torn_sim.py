"""Fight simulator for weapons whose bonuses depend on what has happened so far.

The exact dynamic programs in torn_model.py assume every attack looks the same. Assassinate (first attack
only), Focus and Frenzy (streaks), Blindside (full-life only), Cripple, Weaken, Eviscerate and Motivation (stacks)
and Rage / Fury / Double Tap (extra actions) break that, so a weapon with any of them is simulated instead: thousands of fights run side by side
with numpy, using the same turn rules as the exact solvers (rounds per attack, reloads, the fallback weapon
once the ammo is gone, Bleed ticks). With a fixed random seed the same weapon always gives the same number.
The result carries a standard error so you can see how much the simulation can move.

Rules (see also the README):
- Frenzy and Focus: the accuracy value (weapon accuracy + your accuracy bonus) is multiplied by (1 + Frenzy%) per
  successive hit and (1 + Focus%) per successive miss before the usual hit chance formula. Frenzy also multiplies
  damage by (1 + Frenzy%) per successive hit. Sure Shot is applied last. Streaks are capped at 25, the longest a
  fight can last.
- Blindside adds its % to the damage bonus while the defender is at full life.
- Motivation: on a hit that does damage, chance to add a stack (max 5); each stack raises your Strength and Speed
  by 10% (every stat, but only those two matter here) for the rest of the fight, including the fallback weapon.
- Assassinate adds its % to the weapon's damage bonus on the first attack of the fight only.
- Cripple / Weaken: on a hit that does damage, chance to add a stack (max 3). Each stack takes 25% off the
  defender's Dexterity / Defense for the rest of the fight. Eviscerate: the first damaging hit makes the
  defender take (1 + Eviscerate%) damage for the rest of the fight (it does not stack).
- Rage (2-8 actions, uniform), Fury (2 actions) and Double Tap (2 actions, firearms may use it; the extra hit
  uses no extra ammo) roll their own hit and damage for each extra action but apply no on-hit effects (no Bleed,
  debuffs, Motivation or streak changes). Rage is checked before Fury and Double Tap. Rage and Fury are melee only.
- Debuffs also apply to the fallback weapon. Streaks are lost when the fight switches to the fallback weapon.
"""

from __future__ import annotations

import numpy as np
from dataclasses import replace

import torn_model as tm

SIMULATION_TRIALS = 40_000
SIMULATION_SEED = 20240601
STREAK_CAP = 25      # a fight lasts at most 25 turns, so no streak can pass that
STACK_MAX = 3
MOTIVATION_MAX = 5
MOTIVATION_STEP = 0.10
STACK_STEP = 0.25
MAX_TURNS = 20_000


def _sample(rng, values: np.ndarray, cumulative: np.ndarray, count: int) -> np.ndarray:
    picks = np.searchsorted(cumulative, rng.random(count), side="right")
    return values[np.minimum(picks, len(values) - 1)]


def simulate_kill_time(player: tm.Player, defender: tm.Defender, weapon: tm.Weapon,
                       fallback: tm.Weapon = tm.DEFAULT_FALLBACK,
                       trials: int = SIMULATION_TRIALS, seed: int = SIMULATION_SEED):
    """Returns (mean turns to kill, standard error, % of fights where the ammo ran out)."""
    rng = np.random.default_rng(seed)
    attacker, accuracy, modifier = tm.weapon_effects(player, weapon)
    melee = tm.is_melee(weapon)

    frenzy = (weapon.frenzy_pct or 0) / 100
    focus = (weapon.focus_pct or 0) / 100
    assassinate = weapon.assassinate_pct or 0
    sure = min(1.0, max(0.0, (weapon.sure_shot_chance or 0) / 100))
    cripple_p = (weapon.cripple_chance or 0) / 100
    weaken_p = (weapon.weaken_chance or 0) / 100
    evisc = (weapon.eviscerate_pct or 0) / 100
    bleed_p = (weapon.bleed_proc_chance or 0) / 100
    rage_p = (weapon.rage_chance or 0) / 100
    fury_p = 1 - (1 - (weapon.fury_chance or 0) / 100) * (1 - (weapon.double_tap_chance or 0) / 100)
    blindside = weapon.blindside_pct or 0
    motivation_p = (weapon.motivation_chance or 0) / 100
    m_cap = MOTIVATION_MAX if motivation_p else 0
    n_cap = STREAK_CAP if frenzy else 0
    k_cap = STREAK_CAP if focus else 0
    parts = tm.part_bonuses(weapon)

    # ---- tables -----------------------------------------------------------------------------
    defenders = {}

    def defender_with(cripples: int, weakens: int) -> tm.Defender:
        key = (cripples, weakens)
        if key not in defenders:
            defenders[key] = replace(
                defender, dexterity=defender.dexterity * (1 - STACK_STEP * cripples),
                defense=defender.defense * (1 - STACK_STEP * weakens))
        return defenders[key]

    users = {}

    def user_with(who: tm.Player, motivation: int) -> tm.Player:
        """The attacker with `motivation` Motivation stacks: +10% to every stat (strength and speed matter here)."""
        key = (id(who), motivation)
        if key not in users:
            boost = 1 + MOTIVATION_STEP * motivation
            users[key] = replace(who, strength=who.strength * boost, speed=who.speed * boost) if motivation else who
        return users[key]

    hit_table = np.zeros((n_cap + 1, k_cap + 1, STACK_MAX + 1, m_cap + 1))
    for n in range(n_cap + 1):
        for k in range(k_cap + 1):
            for c in range(STACK_MAX + 1):
                for m in range(m_cap + 1):
                    if c and not cripple_p:
                        hit_table[n, k, c, m] = hit_table[n, k, 0, m]
                        continue
                    base = tm.compute_hit_probability(user_with(attacker, m), defender_with(c, 0), accuracy,
                                                      (1 + frenzy) ** n * (1 + focus) ** k)
                    hit_table[n, k, c, m] = base + (1 - base) * sure

    damage_tables = {}

    def damage_table(n: int, w: int, e: int, first: int, full: int, m: int):
        key = (n, w, e, first, full, m)
        if key not in damage_tables:
            outcomes = tm.build_damage_outcomes(
                user_with(attacker, m), defender_with(0, w), weapon.weapon_damage, weapon.deadeye_damage_bonus,
                weapon.expose_crit_bonus, modifier + (assassinate if first else 0) + (blindside if full else 0),
                weapon.puncture_chance, weapon.penetrate_bonus_pct, parts,
                (1 + frenzy) ** n * ((1 + evisc) if e else 1.0),
                weapon.deadly_chance, weapon.double_edged_chance)
            values = np.array([o.damage for o in outcomes], dtype=np.int64)
            cumulative = np.cumsum([o.probability for o in outcomes])
            damage_tables[key] = (values, cumulative / cumulative[-1])
        return damage_tables[key]

    fallback_tables = {}

    def fallback_damage_table(w: int, e: int, m: int):
        key = (w, e, m)
        if key not in fallback_tables:
            outcomes = tm.build_damage_outcomes(
                user_with(player, m), defender_with(0, w), fallback.weapon_damage, None, None,
                extra_multiplier=(1 + evisc) if e else 1.0)
            values = np.array([o.damage for o in outcomes], dtype=np.int64)
            cumulative = np.cumsum([o.probability for o in outcomes])
            fallback_tables[key] = (values, cumulative / cumulative[-1])
        return fallback_tables[key]

    fallback_hit = np.array([[tm.compute_hit_probability(user_with(player, m), defender_with(c, 0),
                                                         fallback.weapon_accuracy)
                              for m in range(m_cap + 1)] for c in range(STACK_MAX + 1)])

    def ammo_sampler(user, weapon_):
        outcomes = tm.build_ammo_outcomes(user, weapon_.rate_of_fire_min, weapon_.rate_of_fire_max)
        rounds = np.array([r for r, _ in outcomes])
        cumulative = np.cumsum([p for _, p in outcomes])
        return rounds, cumulative / cumulative[-1]

    if not melee:
        main_ammo = ammo_sampler(attacker, weapon)
        fallback_ammo = ammo_sampler(player, fallback)

    def draw_damage(index, tables, first):
        """Damage for the trials in `index`, grouping them by table so each group is one searchsorted.

        The table is picked from each trial's Frenzy streak, debuff stacks, Motivation stacks, whether it is the
        first turn (`first`) and whether the defender is still at full life (Blindside)."""
        out = np.zeros(len(index), dtype=np.int64)
        full = (life[index] >= defender.life).astype(np.int64)
        codes = ((((n[index] * 4 + w[index]) * 2 + e[index]) * 2 + first[index]) * 2 + full) * 6 + m[index]
        for code in np.unique(codes):
            where = np.flatnonzero(codes == code)
            rest, m_value = divmod(int(code), 6)
            rest, full_flag = divmod(rest, 2)
            rest, first_flag = divmod(rest, 2)
            rest, e_flag = divmod(rest, 2)
            n_value, w_value = divmod(rest, 4)
            values, cumulative = tables(n_value, w_value, e_flag, first_flag, full_flag, m_value)
            out[where] = _sample(rng, values, cumulative, len(where))
        return out

    main_tables = damage_table
    fb_tables = lambda n, w, e, first, full, m: fallback_damage_table(w, e, m)       # noqa: E731

    # ---- state ------------------------------------------------------------------------------
    life = np.full(trials, defender.life, dtype=np.int64)
    alive = np.ones(trials, dtype=bool)
    turns = np.zeros(trials, dtype=np.int64)
    n = np.zeros(trials, dtype=np.int64)       # successive hits (Frenzy)
    k = np.zeros(trials, dtype=np.int64)       # successive misses (Focus)
    c = np.zeros(trials, dtype=np.int64)       # Cripple stacks
    w = np.zeros(trials, dtype=np.int64)       # Weaken stacks
    e = np.zeros(trials, dtype=np.int64)       # Eviscerate active
    m = np.zeros(trials, dtype=np.int64)       # Motivation stacks
    bleed_damage = np.zeros(trials, dtype=np.int64)
    bleed_tick = np.zeros(trials, dtype=np.int64)
    bleed_on = np.zeros(trials, dtype=bool)
    zeros = np.zeros(trials, dtype=np.int64)
    if not melee:
        rounds = np.full(trials, weapon.clip_size, dtype=np.int64)
        clips = np.full(trials, attacker.clip_count, dtype=np.int64)
        in_fallback = np.zeros(trials, dtype=bool)
        fb_rounds = np.zeros(trials, dtype=np.int64)
        fb_clips = np.zeros(trials, dtype=np.int64)
        swapped = np.zeros(trials, dtype=bool)

    for _turn in range(MAX_TURNS):
        if not alive.any():
            break
        turns += alive

        if melee:
            main_attack = alive.copy()
            fallback_attack = np.zeros(trials, dtype=bool)
        else:
            in_main = alive & ~in_fallback
            empty = in_main & (rounds == 0)
            reload_main = empty & (clips > 1)
            swap = empty & (clips == 1)
            main_attack = in_main & ~empty
            in_fb = alive & in_fallback
            empty_fb = in_fb & (fb_rounds == 0)
            reload_fb = empty_fb & (fb_clips > 1)
            refresh = empty_fb & (fb_clips == 1)
            fallback_attack = (in_fb & ~empty_fb) | refresh | swap
            # reloads and swaps
            clips[reload_main] -= 1
            rounds[reload_main] = weapon.clip_size
            in_fallback[swap] = True
            swapped[swap] = True
            n[swap] = 0
            k[swap] = 0
            for group in (swap, refresh):
                fb_rounds[group] = fallback.clip_size
                fb_clips[group] = player.clip_count
            fb_clips[reload_fb] -= 1
            fb_rounds[reload_fb] = fallback.clip_size

        first = (turns == 1).astype(np.int64)
        turn_damage_hit = np.zeros(trials, dtype=np.int64)     # damage of this turn's main hit (for Bleed)
        proc = np.zeros(trials, dtype=bool)

        # ---- main weapon attack ----
        index = np.flatnonzero(main_attack)
        if len(index):
            if not melee:
                used = _sample(rng, *main_ammo, len(index))
                rounds[index] -= np.minimum(used, rounds[index])
            hit = rng.random(len(index)) < hit_table[n[index], k[index], c[index], m[index]]
            hit_index = index[hit]
            damage = draw_damage(hit_index, main_tables, first) if len(hit_index) else zeros[:0]
            life[hit_index] -= damage
            turn_damage_hit[hit_index] = damage
            landed = hit_index[damage > 0]
            if cripple_p:
                c[landed] = np.minimum(STACK_MAX, c[landed] + (rng.random(len(landed)) < cripple_p))
            if weaken_p:
                w[landed] = np.minimum(STACK_MAX, w[landed] + (rng.random(len(landed)) < weaken_p))
            if evisc:
                e[landed] = 1
            if motivation_p:
                m[landed] = np.minimum(m_cap, m[landed] + (rng.random(len(landed)) < motivation_p))
            if bleed_p:
                proc[hit_index] = rng.random(len(hit_index)) < bleed_p
            if frenzy:
                n[index] = np.where(hit, np.minimum(n_cap, n[index] + 1), 0)
            if focus:
                k[index] = np.where(hit, 0, np.minimum(k_cap, k[index] + 1))

            # Rage / Fury: extra actions that roll their own hit and damage but change no state.
            if rage_p or fury_p:
                rage = rng.random(len(index)) < rage_p
                fury = ~rage & (rng.random(len(index)) < fury_p)
                extras = np.zeros(trials, dtype=np.int64)
                extras[index[rage]] = rng.integers(2, 9, size=int(rage.sum())) - 1
                extras[index[fury]] = 1
                for step in range(7):
                    extra_index = np.flatnonzero(main_attack & (extras > step) & (life > 0))
                    if not len(extra_index):
                        break
                    extra_hit = extra_index[rng.random(len(extra_index))
                                            < hit_table[n[extra_index], k[extra_index], c[extra_index], m[extra_index]]]
                    if len(extra_hit):
                        life[extra_hit] -= draw_damage(extra_hit, main_tables, first)

        # ---- fallback weapon attack ----
        index = np.flatnonzero(fallback_attack)
        if len(index):
            used = _sample(rng, *fallback_ammo, len(index))
            fb_rounds[index] -= np.minimum(used, fb_rounds[index])
            hit = rng.random(len(index)) < fallback_hit[c[index], m[index]]
            hit_index = index[hit]
            if len(hit_index):
                life[hit_index] -= draw_damage(hit_index, fb_tables, zeros)

        # ---- Bleed tick, then a new proc replaces the old bleed ----
        if bleed_p:
            ticking = np.flatnonzero(alive & bleed_on)
            if len(ticking):
                percent = tm.BLEED_FIRST_TICK_PERCENT - tm.BLEED_TICK_DECAY_PERCENT * bleed_tick[ticking]
                life[ticking] -= np.rint(bleed_damage[ticking] * percent / 100).astype(np.int64)
                bleed_tick[ticking] += 1
                bleed_on[ticking[bleed_tick[ticking] >= tm.BLEED_TICK_COUNT]] = False
            starting = np.flatnonzero(proc & alive)
            bleed_on[starting] = True
            bleed_damage[starting] = turn_damage_hit[starting]
            bleed_tick[starting] = 0

        alive &= life > 0
    else:
        raise RuntimeError("Simulation did not finish; the weapon barely does any damage.")

    mean = float(turns.mean())
    error = float(turns.std(ddof=1) / np.sqrt(trials))
    depletion = 0.0 if melee else float(swapped.mean() * 100)
    return mean, error, depletion
