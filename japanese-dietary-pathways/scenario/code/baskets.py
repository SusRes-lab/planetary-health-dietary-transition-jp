"""Build the 2019 Japanese dietary counterfactuals from group-average food intakes."""

import numpy as np
import pandas as pd

VEG = list(range(25, 36))
FRUIT = list(range(39, 44))
PULSES = list(range(18, 24))
FISH = list(range(48, 61))
MEAT = list(range(61, 70))


def reallocate(g, energy, remove, fraction, recipients):
    """Remove a fraction of each food in the source pool. Allocate energy by weight."""
    q = g.copy()
    released = (g[remove] @ energy[remove]) * fraction
    q[remove] *= 1 - fraction
    for ids, share in recipients:
        q[ids] *= 1 + released * share / (g[ids] @ energy[ids])
    return q


def flex_baskets(g, d):
    energy = d.Energy
    total_kcal = g @ energy
    soy, other = PULSES[:-1], PULSES[-1:]
    dry = d.Protein / 0.338
    dry.loc[23] = d.Protein.loc[23] / 0.208
    milk = d.Calcium / d.Calcium.loc[71]
    cereals, roots = list(range(1, 13)), list(range(13, 17))
    for name in ["Flex", "Flex split", "Flex_S6_fixed", "Flex_range", "Flex_fish_point"]:
        k = 1 if name == "Flex_S6_fixed" else total_kcal / 2500
        ranges = name == "Flex_range"
        q = g.copy()

        def bound(ids, lower=0, upper=np.inf, weight=None):
            level = q[ids].sum() if weight is None else q[ids] @ weight[ids]
            target = np.clip(level, lower, upper)
            if level:
                q[ids] *= target / level
            else:
                assert target == 0

        q.loc[63] = 0
        bound([61, 62, 64, 67, 68, 69], upper=(28 if ranges else 14) * k)
        bound([65, 66], upper=(58 if ranges else 29) * k)
        bound([70], upper=(25 if ranges else 13) * k)
        bound(list(range(71, 76)), upper=(500 if ranges else 250) * k, weight=milk)
        fish_upper = 100 * k if ranges else (28 * k if name == "Flex_fish_point" else np.inf)
        bound(FISH, lower=0 if ranges else 28 * k, upper=fish_upper)
        bound(VEG, lower=(200 if ranges else 300) * k, upper=600 * k if ranges else np.inf)
        bound(FRUIT, lower=(100 if ranges else 200) * k, upper=300 * k if ranges else np.inf)
        bound([24], lower=0 if ranges else 50 * k, upper=75 * k if ranges else np.inf)
        if name in ["Flex split", "Flex_S6_fixed"] or ranges:
            bound(
                soy, lower=0 if ranges else 25 * k, upper=50 * k if ranges else np.inf, weight=dry
            )
            bound(
                other,
                lower=0 if ranges else 50 * k,
                upper=100 * k if ranges else np.inf,
                weight=dry,
            )
        else:
            bound(PULSES, lower=75 * k, weight=dry)
        bound([17], upper=min(31 * k, 0.05 * total_kcal / 4))
        pool = cereals + roots
        allowance = 860 * k
        if ranges:
            bound(roots, upper=100 * k)
            bound([78], lower=20 * k, upper=80 * k)
            pool = cereals
            allowance = 0.60 * total_kcal
        available = q[pool] @ energy[pool]
        q[pool] *= min(available + total_kcal - q @ energy, allowance) / available
        q.loc[78] += (total_kcal - q @ energy) / energy.loc[78]
        yield name, q


def wsk_baskets(g, d, reported_kcal, reported_sodium):
    energy, protein = d.Energy, d.Protein
    total_kcal = g @ energy
    meat, fresh_fish, soy = [61, 62, 63], list(range(48, 53)), PULSES[:-1]
    available = g[meat] @ protein[meat]
    variants = [
        ("WSK", reported_kcal / 2200, 0.5),
        ("WSK_anchor2000", reported_kcal / 2000, 0.5),
        ("WSK_absolute", 1, 0.5),
        ("WSK_fish", 1, 1),
        ("WSK_soy", 1, 0),
    ]
    for name, k, fish_share in variants:
        q = g.copy()
        swap = min(6 * k, available)
        q[meat] *= 1 - swap / available
        for ids, share in [(fresh_fish, fish_share), (soy, 1 - fish_share)]:
            q[ids] *= 1 + swap * share / (g[ids] @ protein[ids])
        for ids, measured, target in [(VEG, list(range(25, 39)), 350 * k), (FRUIT, FRUIT, 200 * k)]:
            q[ids] *= 1 + max(0, target - g[measured].sum()) / g[ids].sum()
        excess = q @ energy - total_kcal
        if excess > 0:
            pool = [5, *range(81, 89)]
            q[pool] *= 1 - excess / (q[pool] @ energy[pool])
        else:
            q.loc[1] -= excess / energy.loc[1]
        yield name, q
        if name == "WSK_absolute":
            # Seven grams salt equivalent, with proportional adjustment of condiments.
            salt = d.Sodium * (reported_sodium / (g @ d.Sodium)) * 2.54 / 1000
            condiments = [93, 94, 96]
            released = q[condiments] @ energy[condiments]
            removable = q[condiments] @ salt[condiments] - released / energy.loc[1] * salt.loc[1]
            scale = max(0, q @ salt - 7) / removable
            low = q.copy()
            low[condiments] *= 1 - scale
            low.loc[1] += scale * released / energy.loc[1]
            yield "WSK_salt7", low


def scenarios(g, d, reported_kcal, reported_sodium):
    energy = d.Energy
    produce = VEG + FRUIT
    crop_pools = [list(range(1, 13)), PULSES, VEG, FRUIT]
    released_shares = [g[ids] @ energy[ids] for ids in crop_pools]
    for percent in [25, 50, 75, 100]:
        variants = [
            ("", [(PULSES, 2 / 3), (produce, 1 / 3)]),
            ("_legacy_75", [(PULSES, 0.75), (produce, 0.25)]),
            ("_equal_four", list(zip(crop_pools, [0.25] * 4))),
            (
                "_baseline_plant_mix",
                list(zip(crop_pools, np.array(released_shares) / sum(released_shares))),
            ),
        ]
        for rule, shares in variants:
            yield f"Ani-{percent}{rule}", reallocate(
                g, energy, list(range(48, 76)), percent / 100, shares
            )
    for name, recipient in [("PSC", PULSES), ("PSC_add_fish", FISH)]:
        yield name, reallocate(g, energy, MEAT, 1, [(recipient, 2 / 3), (produce, 1 / 3)])
    dairy = list(range(71, 76))
    for name in ["VGT", "VGN", "VGN_soy", "VGN_soy_fort"]:
        vegan = name != "VGT"
        soy_drink = name.startswith("VGN_soy")
        animal = MEAT + FISH + ([70] if vegan else []) + (dairy if vegan and not soy_drink else [])
        q = reallocate(g, energy, animal, 1, [(PULSES, 2 / 3), (produce, 1 / 3)])
        if soy_drink:
            q.loc[99] = g[dairy] @ energy[dairy] / energy.loc[99]
            q[dairy] = 0
        fats = [79, 76, 95] if vegan else [79]
        q.loc[78] += g[fats] @ energy[fats] / energy.loc[78]
        q[fats] = 0
        yield name, q
    yield from wsk_baskets(g, d, reported_kcal, reported_sodium)
    yield from flex_baskets(g, d)
