"""Reconstruct per-100-g food densities from 2017 and 2019 NHNS Table 9."""

import numpy as np
import pandas as pd


def reconstruct(source):
    table = pd.read_csv(source, dtype={"codes": str})
    current = table[table.year == 2019]
    step = 10.0 ** -current.groupby("nutrient").decimals.max()
    leaves = table[table.is_leaf].assign(food_code=lambda x: x.codes.astype(int))
    values = leaves.pivot_table(
        index=["food_code", "nutrient"], columns="year", values=["value", "grams"]
    )
    values.columns = [f"{name}{year}" for name, year in values.columns]
    values = values.reset_index()
    early = np.divide(
        values.value2017, values.grams2017, out=np.zeros(len(values)), where=values.grams2017 > 0
    )
    values["prior"] = values.grams2019 * early
    categories = current[current.is_category].drop_duplicates(["codes", "nutrient"])
    membership = {int(code): key for key in categories.codes.unique() for code in key.split()}
    values["category"] = values.food_code.map(membership)
    subtotal = categories.set_index(["codes", "nutrient"]).value
    half_step = values.nutrient.map(step) / 2
    values["low"] = np.where(values.grams2019 > 0, np.maximum(0, values.value2019 - half_step), 0)
    values["high"] = np.where(values.grams2019 > 0, values.value2019 + half_step, 0)
    values["scale"] = 1.0
    for (category, nutrient), group in values.groupby(["category", "nutrient"]):
        lower = max(0, subtotal.at[(category, nutrient)] - step[nutrient] / 2)
        upper = subtotal.at[(category, nutrient)] + step[nutrient] / 2
        prior = group.prior.to_numpy().copy()
        low, high = group.low.to_numpy(), group.high.to_numpy()
        if prior.sum() == 0 and low.sum() < lower:
            prior = group.grams2019.to_numpy() * lower / group.grams2019.sum()
            values.loc[group.index, "prior"] = prior
        mid = np.clip(prior, low, high).sum()
        target = np.clip(mid, lower, upper)
        if prior.sum() > 0 and abs(mid - target) > 1e-12 and low.sum() <= target <= high.sum():
            lo_scale, hi_scale = 0.0, 50.0
            for _ in range(100):
                factor = (lo_scale + hi_scale) / 2
                if np.clip(factor * prior, low, high).sum() < target:
                    lo_scale = factor
                else:
                    hi_scale = factor
            values.loc[group.index, "scale"] = (lo_scale + hi_scale) / 2
    contribution = np.clip(values.prior * values.scale, values.low, values.high)
    per_g = np.divide(
        contribution,
        values.grams2019,
        out=np.asarray(early * values.scale).copy(),
        where=values.grams2019 > 0,
    )
    return values[["food_code", "nutrient"]].assign(density_per_100g=100 * per_g)
