# 2019 dietary scenarios

This module rebuilds Figure 3, Supplementary Figures 2–6 and Supplementary Tables 4–7. The supplied CSVs in `source_data/` can be used directly. The Python program generates them afresh from the tabulated survey inputs, dose–response parameters and aggregated environmental results in `inputs/`. The `reference/` directory contains reference images for Figures S2–S6. The Figure 3 exports are in `../publication/figures/`. Environmental drawing data are supplied at the resolutions given below.

Run from the root of the repository. Python 3.12, NumPy 1.26.4, pandas 2.2.2 and Matplotlib 3.9.2 were used for the reference output. Install these dependencies in your Python environment. Arial on the reference system is used when available, with DejaVu Sans as a fallback. A font change can affect line breaks and rendering.

```sh
python scenario/code/build.py --out output/scenario
python scenario/code/verify.py --out output/scenario
```

The public run writes PNG, PDF and SVG versions of all six figures, panel values and table values. The optional licensed run recomputes all 408 diet–group footprint totals, checks the resulting mean changes against the 33 released scenario summaries, and draws a full-precision set in the separate local `licensed_results/` output directory. Supply a locally obtained CSV of the study's per-gram coefficients to use it.

```sh
python scenario/code/build.py --licensed-coefficients path/to/food_coefficients.csv --out output/scenario-licensed
```

## Find a figure or table

Paths below are relative to `source_data/`. Costs are JPY per person per day. Food amounts are edible grams per person per day. Summary statistics give each of the 12 age–sex group means equal weight.

| Publication item | Figure or table source | Values and conventions |
|---|---|---|
| Fig. 3a | `Figure_3a_PIF.csv` | PIF in percent for four disease outcomes and nine main pathways. The point estimates average the group-specific PIFs. |
| Fig. 3b | `Figure_3b_footprints_cost.csv` | For each metric, the main change (suffixed `_pct`) is 100 × (mean scenario footprint / mean 2019 footprint − 1), provided to 0.01 percentage point. The additional `_figure_pct` columns give the one-decimal numbers printed on the figure, which were rounded directly from full precision. Cost uses a difference in JPY. The NBS difference applies to panel c. |
| Fig. 3c | `Figure_3c_baseline_ratios.csv`, `Figure_3c_nutrient_changes.csv`, `Figure_3b_footprints_cost.csv` | Baseline reference ratios, mean percent change in nutrient intake, count of groups below the reference, capping status and mean change in NBS. A ring denotes ≥6 groups below reference. Individual nutrient contributions to the NBS change are in `Figure_3_source_NBS_contributions_by_nutrient.csv`. |
| Supplementary Fig. 2 | `Figure_S2_data.csv` | Greenhouse gas emissions, kg CO₂e per person per day. Each row gives the 11 food-group contributions for a pathway and demographic group. |
| Supplementary Fig. 3 | `Figure_S3_data.csv` | Cropland, m²·year per person per day, in the same layout. |
| Supplementary Fig. 4 | `Figure_S4_data.csv` | Consumptive blue water, m³ per person per day, in the same layout. |
| Supplementary Fig. 5 | `Figure_S5_data.csv` | Mineral phosphorus fertilizer, g P per person per day, in the same layout. |
| Supplementary Fig. 6 | `Figure_S6_GHG_kg.csv`, `Figure_S6_cropland_m2yr.csv`, `Figure_S6_bluewater_m3.csv`, `Figure_S6_P_g.csv` | Each food-group change is expressed as a percentage of the **total** baseline footprint across all groups of food. Color saturates at ±15%. |
| Supplementary Table 4 | `Table_S4_NBS.csv` | Baseline and nine pathways × 12 age–sex groups. Values derive from 22 equally weighted, energy-adjusted reference ratios, capped at one. |
| Supplementary Table 5 | `Table_S5_replacement_rules.csv` and `Table_S5_as_displayed.csv` | Numerical results and publication display, respectively, for baseline, nine main and 24 sensitivity scenarios. Environmental means are provided to 0.01 percentage point. The earlier comparison table used a two-decimal intermediate export before formatting most outcomes to one decimal. The three energy-anchor WSK rows used full precision directly. For example, the Ani-25 daily cost increase is 8.146873 JPY, entered the intermediate table as 8.15, and appears in print as +8.2. This explains a 0.1 difference in 14 cells versus direct one-step rounding. |
| Supplementary Table 6 | `Table_S6_PIF_by_group.csv` | 432 unrounded estimates, one per pathway, age–sex group and disease. |
| Supplementary Table 7 | `Table_S7_PIF_uncertainty.csv` | 72 sets of point estimates and 95% uncertainty bounds: nine pathways × four diseases × two within-curve parameter correlation assumptions. Shared draws are applied across both baskets and all 12 groups before taking percentiles of the mean PIF. |
| Results, Pareto comparison | `pareto.csv` | Comparison on the ten group-mean central estimates. A blank field denotes a non-dominated pathway. PSC dominates WSK. |

`scenario_baskets.csv` contains the group-specific baseline and counterfactual grams used in the model. `scenario_outcomes.csv` contains NBS and retail cost for all 408 combinations including the baseline. Environmental means for the 33 counterfactuals are in `inputs/mean_footprint_changes.csv`. `main_nutrient_profiles.csv` gives uncapped intake and reference ratios and each nutrient’s contribution to the score change.

## Inputs and computation

- `baseline_foods.csv` supplies 2019 NHNS Table 5 age–sex means and study-derived retail prices per edible gram. The original NHNS workbook name, cell and price basis accompany each food. IDs 1–98 are the NHNS food categories. ID 68 has no retail price and is excluded from costing. ID 99 represents an added soy beverage for the two beverage sensitivity rules and has zero baseline grams. The study's 2019 retail-price proxy for the beverage is RPS item 1983, assuming 1 g/mL.
- `nhns_table9_extract.csv` supplies 2017 and 2019 NHNS Table 9 totals and food-level entries with workbook and cell references. `nutrient_density.py` constrains the earlier food composition to the rounded 2019 food and category totals. The result is checked against `nutrient_density.csv`, which preserves the precision of the analysis workbook. `nutrition_reference.csv` contains 2019 NHNS group-mean nutrient and energy intakes, the dietary reference values and their units. `baseline_sodium.csv` supplies the matching group sodium means for the salt sensitivity.
- `soy_beverage_density.csv` gives nutrients per 100 g for the unfortified and fortified sensitivity formulations. The unfortified formulation uses Japanese food-composition entry 04053 with n-3 and n-6 fatty acid values of 0.20 and 1.79 g per 100 g. The fortified formulation sets calcium to 120 mg, riboflavin to 0.21 mg, vitamin B12 to 0.38 µg and vitamin D to 0.75 µg per 100 g. These beverage nutrients enter directly; the 98 original food categories use sex- and age-specific baseline calibration.
- `scenario_rules.csv` maps every stable code to the replacement rule, in Supplementary Table 5 order. `baskets.py` implements the exchanges and checks that all 396 counterfactual group diets retain baseline reconstructed energy. Flex uses the reconstructed energy of the food basket divided by 2,500 kcal. WSK uses reported NHNS energy divided by 2,200 kcal; two variants use absolute targets and a 2,000-kcal anchor.
- `dose_response_functions.csv` gives the food IDs, input doses, estimates, 95% bounds, article DOIs and source locations. `dose_response_knots.csv` contains the published nonlinear curve values used by the four outcomes in the table. `health.py` interpolates log relative risks, uses constant endpoints beyond the knot range, and shares each random draw across baseline and counterfactual intakes. There are 10,000 draws per correlation model (seed 20261120).
- `main_food_group_footprints.csv` gives daily scenario footprints summed to the 11 plotted groups for each of the 108 main pathway–demographic combinations. Values are rounded to 0.01 kg CO₂e, 0.01 m²·year cropland, 0.002 m³ water and 0.02 g mineral P per person per day. `main_food_group_changes.csv` gives Fig. S6 heatmap contributions to 0.1 percentage point of the total baseline footprint. `mean_footprint_changes.csv` gives the scenario-level percentage changes used for Fig. 3 and Table S5 to 0.01 percentage point alongside their printed values. The printed values preserve the publication's rounding order. These environmental resolutions retain the figure/table information while avoiding exact recovery of the underlying licensed food-level coefficients by solving many simultaneous equations. Published stacks correspond to unrounded totals; the rounded public inputs can slightly shift a bar boundary. The embedded artwork is included for comparison.
- Rerunning the food-level life-cycle inventory step requires matching licensed IDEA and ecoinvent inputs and the study's system boundary. The optional verification accepts one row per NHNS food ID 1–98, with columns `id` (or `FoodID`), `GHG_kg`, `cropland_m2yr`, `bluewater_m3`, and `P_g`, each **per edible gram**. Added beverage ID 99 uses ID 22 as its common environmental proxy. The public module includes no process records, per-food LCI coefficients or upstream matrices.

## Numerical checks

All 10,584 main-scenario NHNS food amounts matched the archived analyzed baskets (maximum deviation below 4 × 10⁻¹³ g). All 120 Table 4 scores, 432 Table 6 estimates and 72 Table 7 point-estimate/interval sets match the tabulated values after rounding. The Table 5 display file recovers the printed values. The optional coefficient replay reproduced the underlying four full-precision footprint totals for all 408 diet–group records in the local validation. Supplementary Figs. 2–6 were independently redrawn from the full-precision aggregate data and matched the final embedded RGB images before rounding. The public drawings use the stated resolution; all reported values and all Table 5 display values were verified after rounding. Figure 3 reproduces the printed panel values. Word’s original 1,379 × 1,347-pixel version is included in the reference directory.

In the archived sensitivity data, “plain soy drink” (VGN_soy) denotes the unfortified soy beverage and “fortified soy drink” (VGN_soy_fort) denotes the fortified soy beverage in Table S5. These labels refer to the modeled beverage used to replace dairy energy.
