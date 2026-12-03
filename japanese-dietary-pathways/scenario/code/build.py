"""Recreate the main figure, supplementary figures and tables for the dietary scenarios."""

import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from baskets import scenarios, VEG, FRUIT, PULSES, FISH
from health import DISEASES, compute_pif
from nutrient_density import reconstruct

MODULE = Path(__file__).resolve().parents[1]
MAIN = ["Ani-25", "Ani-50", "Ani-75", "Ani-100", "PSC", "VGT", "VGN", "WSK", "Flex"]
METRICS = ["GHG_kg", "cropland_m2yr", "bluewater_m3", "P_g"]
KEY = ["scenario", "sex", "age"]


def save(table, dest, name):
    table.to_csv(dest / (name + ".csv"), index=False)


def build(dest, coefficients=None, plot=True):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    inp = MODULE / "inputs"
    read = lambda name: pd.read_csv(inp / (name + ".csv"))
    foods = read("baseline_foods")
    density_records = reconstruct(inp / "nhns_table9_extract.csv")
    source_density = read("nutrient_density").set_index(["food_code", "nutrient"]).sort_index()
    new_density = density_records.set_index(["food_code", "nutrient"]).sort_index()
    np.testing.assert_allclose(
        new_density.density_per_100g, source_density.density_per_100g, atol=1e-7
    )
    # Use the distributed precision of the density workbook for exact archival reproducibility.
    density = source_density.density_per_100g.unstack() / 100
    soy = read("soy_beverage_density").set_index("nutrient") / 100
    density.loc[99, soy.index] = soy.ordinary
    density.loc[99, "Sodium"] = 0  # Only used to calculate WSK salt, which adds no beverage.
    ref = read("nutrition_reference")
    sodium = read("baseline_sodium").set_index(["sex", "age"]).sodium_mg_per_day
    nutrients = sorted(ref.nutrient.unique())
    assert len(nutrients) == 22 and density[nutrients].notna().all().all()
    baskets, scores, cost = [], [], []
    for (sex, age), f in foods.groupby(["sex", "age"]):
        f = f.set_index("id").sort_index()
        g = f.baseline_g
        d = density.copy()
        assert not (g.gt(0) & d.Energy.isna()).any()
        d["Energy"] = d.Energy.fillna(0)
        d["Sodium"] = d.Sodium.fillna(0)
        r = ref[(ref.sex == sex) & (ref.age == age)].set_index("nutrient").loc[nutrients]
        reported = r.energy_intake.iloc[0]
        assert r.energy_intake.nunique() == 1
        scale = r.intake / (g @ d[nutrients])
        ratios = r.energy_reference / r.energy_intake / r.reference
        for name, q in [("2019", g), *scenarios(g, d, reported, sodium.at[(sex, age)])]:
            assert q.min() >= -1e-8 and abs((q - g) @ d.Energy) < 1e-7
            assert set(f.index[f.unit_price.isna()]) == {
                68
            }  # 97-priced-food boundary for the original 98 NHNS categories.
            diff = q - g
            baskets.append(
                pd.DataFrame({"id": g.index, "baseline_g": g.values, "grams": q.values}).assign(
                    scenario=name, sex=sex, age=age
                )
            )
            cost.append((name, sex, age, (q * f.unit_price).sum(), (diff * f.unit_price).sum()))
            # NHNS reported group intake anchors the change for the 98 foods.
            # Added soy beverages have zero baseline and enter at formulation strength.
            form = soy.fortified if name == "VGN_soy_fort" else soy.ordinary
            intake = (
                r.intake
                + (diff.drop(99) @ d.loc[diff.drop(99).index, nutrients]) * scale
                + q.loc[99] * form[nutrients]
            )
            old, new = r.intake * ratios, intake * ratios
            scores.append(
                pd.DataFrame(
                    dict(
                        baseline_intake=r.intake,
                        scenario_intake=intake,
                        baseline_ratio=old,
                        scenario_ratio=new,
                        delta_NBS_points=(new.clip(upper=1) - old.clip(upper=1)) * 100 / 22,
                    )
                )
                .reset_index()
                .assign(scenario=name, sex=sex, age=age)
            )
    baskets = pd.concat(baskets, ignore_index=True)
    components = pd.concat(scores, ignore_index=True)
    assert len(baskets) == 34 * 12 * 99 and not baskets.duplicated(KEY + ["id"]).any()
    counts = (
        components.assign(NBS=components.scenario_ratio.clip(upper=1) * 100)
        .groupby(KEY, as_index=False)
        .agg(NBS=("NBS", "mean"), dNBS=("delta_NBS_points", "sum"))
    )
    costs = pd.DataFrame(cost, columns=KEY + ["cost_JPY", "delta_JPY"])
    save(baskets, dest, "scenario_baskets")
    save(components[components.scenario.isin(MAIN)], dest, "main_nutrient_profiles")
    footprints = read("main_food_group_footprints")
    public_means = read("mean_footprint_changes").set_index("scenario")
    pct_cols = [m + "_pct" for m in METRICS]
    prof = costs.merge(counts, on=KEY, validate="one_to_one")
    save(prof, dest, "scenario_outcomes")
    outcomes = (
        prof.groupby("scenario")[["NBS", "dNBS", "cost_JPY", "delta_JPY"]]
        .mean()
        .join(public_means[pct_cols])
    )
    if coefficients is not None:
        licensed = pd.read_csv(coefficients).rename(columns={"FoodID": "id"}).set_index("id")
        assert (
            sorted(licensed.index) == list(range(1, 99))
            and np.isfinite(licensed[METRICS]).all().all()
        )
        licensed.loc[99] = licensed.loc[22]
        amounts_by_food = baskets.join(licensed[METRICS], on="id", validate="many_to_one")
        amounts_by_food[METRICS] = amounts_by_food[METRICS].mul(amounts_by_food.grams, axis=0)
        exact = amounts_by_food.groupby(KEY, as_index=False)[METRICS].sum()
        assert len(exact) == 408
        means = exact.groupby("scenario")[METRICS].mean()
        change = 100 * (means / means.loc["2019"] - 1)
        for m in METRICS:
            np.testing.assert_allclose(
                change[m].round(2).drop("2019").sort_index(),
                public_means[m + "_pct"].dropna().sort_index(),
                atol=1e-10,
            )
        local = dest / "licensed_results"
        local.mkdir(exist_ok=True)
        save(exact, local, "scenario_footprints_by_group")

        # Regenerate the publication-pressure panels at full licensed precision.
        food_groups = {
            "Grains / tubers": range(1, 17),
            "Sugar": [17],
            "Legumes / nuts": range(18, 25),
            "Vegetables / fungi": [*range(25, 39), 46, 47],
            "Fruit": range(39, 46),
            "Fish": range(48, 61),
            "Meat / eggs": range(61, 71),
            "Dairy": range(71, 76),
            "Fats": range(76, 81),
            "Sweets / beverages": range(81, 93),
            "Condiments": range(93, 99),
        }
        main_foods = baskets[baskets.scenario.isin(MAIN) & baskets.id.le(98)].copy()
        main_foods["food_group"] = main_foods.id.map(
            {i: k for k, ids in food_groups.items() for i in ids}
        )
        changes = []
        for metric in METRICS:
            coef = main_foods.id.map(licensed[metric])
            main_foods["new_" + metric] = main_foods.grams * coef
            main_foods["baseline_" + metric] = main_foods.baseline_g * coef
            delta = main_foods["new_" + metric] - main_foods["baseline_" + metric]
            total = main_foods.loc[main_foods.scenario.eq("WSK"), "baseline_" + metric].sum() / 12
            result = (
                main_foods.assign(change=delta).groupby(["scenario", "food_group"]).change.sum()
                / 12
            )
            changes.append(
                (100 * result / total).rename("pct_of_baseline").reset_index().assign(metric=metric)
            )
        exact_groups = main_foods.groupby(KEY + ["food_group"], as_index=False)[
            ["new_" + m for m in METRICS]
        ].sum()
        from supplementary_figures import draw as draw_exact_supp

        if plot:
            draw_exact_supp(exact_groups, pd.concat(changes), local)

    pif, ci = compute_pif(
        baskets[baskets.scenario != "2019"],
        read("dose_response_functions"),
        read("dose_response_knots"),
        MAIN,
    )
    main_pif = pif[pif.scenario.isin(MAIN)]
    save(main_pif, dest, "Table_S6_PIF_by_group")
    save(ci, dest, "Table_S7_PIF_uncertainty")
    save(counts[counts.scenario.isin(["2019", *MAIN])][KEY + ["NBS"]], dest, "Table_S4_NBS")
    means = pif.pivot_table(index="scenario", columns="disease", values="PIF_pct")[DISEASES]
    means.columns.name = None
    basket_values = baskets.pivot(index=KEY, columns="id", values="grams")
    amounts = (
        pd.DataFrame(
            {
                k: basket_values[ids].sum(axis=1)
                for k, ids in {
                    "fruit_vegetables_g": VEG + FRUIT,
                    "pulses_soy_g": PULSES,
                    "fish_shellfish_g": FISH,
                }.items()
            }
        )
        .groupby("scenario")
        .mean()
    )
    cols = ["dNBS", *[k + "_pct" for k in METRICS], "delta_JPY"]
    rules = read("scenario_rules").set_index("scenario")
    tab5 = rules.join(amounts).join(means).join(outcomes[cols])
    tab5.loc["2019", cols] = np.nan
    save(tab5.reset_index(), dest, "Table_S5_replacement_rules")
    # Reproduce the table's display from the precision used when it was prepared.
    # The first export rounded most non-intake outcomes to two decimals; the
    # energy-scaled WSK rows were appended directly from full-precision results.
    formatted = tab5.copy().astype(object)
    values = list(amounts.columns) + DISEASES + cols
    for name in tab5.index:
        for j, col in enumerate(values):
            value = tab5.at[name, col]
            if pd.isna(value):
                formatted.at[name, col] = ""
                continue
            if col in pct_cols:
                formatted.at[name, col] = public_means.at[name, col.replace("_pct", "_table_pct")]
                continue
            digits = 0 if j < 3 else 2 if col == "dNBS" else 1
            if name not in ["WSK", "WSK_absolute", "WSK_anchor2000"]:
                value = round(value, 0 if j < 3 else 2)
            sign = "+" if j >= 7 and round(value, digits) > 0 else "−" if value < 0 else ""
            formatted.at[name, col] = f"{sign}{abs(value):.{digits}f}"
    save(formatted.reset_index(), dest, "Table_S5_as_displayed")
    save(means.loc[MAIN].reset_index(), dest, "Figure_3a_PIF")
    fig3_outcomes = outcomes.loc[MAIN].copy()
    for m in METRICS:
        fig3_outcomes[m + "_pct"] = public_means.loc[MAIN, m + "_figure_pct"]
    fig3_export = outcomes.loc[MAIN, cols].join(
        public_means.loc[MAIN, [m + "_figure_pct" for m in METRICS]]
    )
    save(fig3_export.reset_index(), dest, "Figure_3b_footprints_cost")
    cmp = (
        outcomes.loc[MAIN, ["dNBS"]].join(means).join(-outcomes.loc[MAIN, pct_cols + ["cost_JPY"]])
    )
    dominated = []
    for name in MAIN:
        diff = cmp - cmp.loc[name]
        winners = diff[(diff >= -1e-9).all(axis=1) & (diff > 1e-9).any(axis=1)].index
        dominated.append((name, "|".join(winners)))
    save(pd.DataFrame(dominated, columns=["scenario", "dominated_by"]), dest, "pareto")
    if plot:
        from figure3 import draw as draw_main
        from supplementary_figures import draw as draw_supp

        draw_main(main_pif, fig3_outcomes, components[components.scenario.isin(MAIN)].copy(), dest)
        draw_supp(footprints, read("main_food_group_changes"), dest)
        if coefficients is not None:
            exact_fig3 = outcomes.loc[MAIN].copy()
            for m in METRICS:
                exact_fig3[m + "_pct"] = change.loc[MAIN, m]
            draw_main(
                main_pif, exact_fig3, components[components.scenario.isin(MAIN)].copy(), local
            )

    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=MODULE / "output")
    parser.add_argument(
        "--licensed-coefficients",
        type=Path,
        help="Optional licensed file: id and four per-gram footprint columns. See README.",
    )
    args = parser.parse_args()
    print(build(args.out, args.licensed_coefficients))
