# Recipe-menu reproduction

From the release root, rebuild the published results with Python:

```sh
python menu/scripts/reproduce.py --out output/menu
python menu/solver/smoke_solver.py
```

The first command reconstructs the 108 pathway-by-demographic cells from the one-day and weekly solver archives, checks them against the published cell data, draws Fig. 4 and exports Supplementary Tables 8–9 and the four numerical sheets of Supplementary Data 2. It checks every menu sheet against the distributed workbook. The second command checks a seven-day food-group infeasibility result without any private input. The reproduction dependencies are NumPy, pandas, Matplotlib and openpyxl. The solver also needs SciPy with HiGHS MILP support (SciPy 1.9 or later). Use Python 3.12, NumPy 1.26.4, pandas 2.2.2, Matplotlib 3.9.2 and Arial for the reference layout. Without Arial the plot falls back to DejaVu Sans. The released per-menu footprint changes are rounded to the two decimals printed in Supplementary Data 2. Compared with the original high-precision drawing, panel a is identical; shifts of plotted values in b,c are below 0.005 percentage point. Numerical tables and published counts reproduce at their displayed precision.

| Publication item | Source files within this directory | Reconstructed outputs |
|---|---|---|
| Fig. 4a | `results/all.csv`, `results/week_summary.csv` → `results/day_week_by_cell.csv` | `Figure_4.png`, PDF, SVG, `Figure_4_source_data.csv`; `NE` is one-day status and `wk` is weekly status. |
| Fig. 4b,c | Weekly feasibility (`wk=Y`) and group-level footprint, NBS and cost columns in the same cell file | Points and medians for 66 weekly menus. `NBS − NBS2019` is in score points; cost change is `100 × (cost / cost2019 − 1)`. |
| Supplementary Table 8 | Day/week cell file, `results/tol_0.5.csv`, `results/tol_2.csv`, `results/week_diagnose.csv` | `Table_S8.csv`, tolerance counts by day/week/status, and weekly diagnostics. `B` means food-group targets with meal structure and variety, `BN` adds nutrition and `BE` adds the four footprints. |
| Supplementary Table 9 | `results/all.csv`: dietary-exclusions-only (`pattern`) runs with the `envmin` objective | `Table_S9.csv`. Largest change is the maximum of the four footprint percentage changes for the selected menu. |
| Supplementary Data 2 | `results/week_menus.csv`, `week_summary.csv`, `all.csv`, `day_week_by_cell.csv`, `week2019_summary.csv` | `Data2_*.csv` reproduces the four numerical sheets of `Supplementary_Data_2_menus.xlsx`. |

The ready-to-use figure/table source CSVs are in `source_data/`. For each status, `Y` means a feasible incumbent was found, `N` is solver-proven infeasibility, and `?` means the solver did not decide within the time limit. Day and week are separate models. Women aged ≥70 under PSC had a feasible single day and a proven-infeasible week. The 12 rows marked `2019` in the historical day/week file are bookkeeping for the one-day baseline, not pathway results. Baseline weekly values come from the separate 12-row benchmark file. Japanese dish titles are identifiers; these files contain no recipe text, photographs or cooking directions.

## Rebuild the dish inputs

```sh
python menu/scripts/prepare_recipes.py --out output/recipe_inputs.npz
```

This reconstructs the 406 × 27 per-serving nutrient matrix, 406 × 98 food-group gram matrix, five Food Guide serving counts and group-specific dashi cost adjustment from the 3,495 coded ingredient rows. The numerical coding file gives whole-recipe mass, edible fraction, food-state multiplier, stated portions, selected composition profile and Food Guide rule. The food assignment file supports split food groups and uses the author's edible gram basis per serving. The dry food table supplies dry and eaten-state water contents from the Japanese composition tables for dried daikon, shiitake and azuki; dried seaweeds retain their original pricing basis. Granulated dashi is repriced from category 97 to 98. Nutrition profiles include central author-assigned proxy values. Per-dish totals reproduce the solver inputs to numerical precision. The starting observations are the authors’ numeric coding of ingredient amounts and selected matches. The 388-recipe base library is documented in [Long et al.](https://doi.org/10.1038/s41597-023-02702-1) and its [version 3 source dataset](https://doi.org/10.6084/m9.figshare.22581394.v3). The per-dish source index gives Ajinomoto recipe card links; recipe instructions, images and copied ingredient prose are excluded. Annotations such as what counts as a main ingredient or a condiment are encoded in the Food Guide rule field, with quantities for executing that rule.

## Optional complete optimization with locally licensed factors

The published-results commands above use archived solutions and need no inventory license. An independent environmental-constrained optimization uses the four study-specific coefficients per gram of edible food in a local CSV. Each row corresponds to a 2019 NHNS category; IDs and names are in `inputs/foods.csv`. Supply `food_id,GHG,Land,Water,P_origin` for IDs 1–98. Units per edible gram are kg CO₂e including land-use change, m²·yr cropland, m³ blue water, and g mineral P respectively. These are calculated from the study's IDEA/ecoinvent inventory mapping and origin-adjusted phosphorus model. A database license alone does not supply this aligned CSV. In the authors’ two intermediate CSV formats, the equivalent command is:

```sh
python menu/solver/prepare_factors.py /local/site_food_groups.csv /local/origin_adjusted_P.csv /local/menu_factors.csv
export MENU_FACTORS=/local/menu_factors.csv
python menu/solver/smoke_solver.py
MENU_OUT="$PWD/output/full-menu-run" python menu/solver/run_full.py
```

The smoke test checks the public food-group result plus two all-constraint cases with those factors. Full runs start in an empty output directory and write all one-day, seven-day, 2019 benchmark, diagnostic and two tolerance result sets. To tabulate an independent run, use `python menu/scripts/reproduce.py --results "$PWD/output/full-menu-run" --out "$PWD/output/full-menu-tables"`. Write these full-precision independent-solve outputs in your local work area. The scripts default to one process; `NPROC` controls parallelism. A worker building a dense weekly model can use substantial RAM. The original runs used up to nine workers, 180 s for one-day feasibility, 120 s for one-day optimization, 600 s for most weeks and 300 s for isolated constraint diagnoses. For tolerance sensitivity the seven-day objective is feasibility. At the published time limits some models had a feasible incumbent without proof of optimality; a fresh solve can return different menus, different medians or an undetermined case on another machine. All 66 feasible pathway weeks in the central archive were time-limited incumbents. Use the archived records to reproduce the figure data.

### Non-inventory model arrays

| File | Contents and units |
|---|---|
| `inputs/cases.csv` | 120 zero-based rows (12 groups × baseline and nine pathways), sex (女 women, 男 men), age, scenario, and the group's 2019 daily energy in kcal. |
| `inputs/dishes.csv` | 406 indexed dishes, original Japanese title, role code and dietary exclusion flags. Roles 0–7 correspond to staple, main, rice/noodle dish, side, soup, dessert, tofu/natto main, and other single foods. |
| `inputs/recipe_inputs.npz` | `center` per-serving nutrient quantities, 406 × 27; `servings` Japanese Food Guide staple, side, main, milk and fruit servings; `grams` corrected edible masses, 406 × 98; `extra_cost` case-by-dish dashi cost adjustments (JPY). |
| `inputs/pathway_inputs.npz` | Group and scenario food masses (`base_grams`, `target_grams`, `bg_grams`; g/day), baseline and background nutrients (order in `nutrients`), nutrition reference values (`ref`), baseline/target NBS, alcohol top-up masses and nutrient quantities per gram, prices in JPY/g, and baseline/target total daily costs. The solver recalculates environmental baselines and targets from edible food masses when locally supplied factors are available. |
| `results/week_todo_2019.csv` | The 12 distinct benchmark row IDs for the weekly model. |

Only the published one-day incumbents carry footprint percentages in the public solver archive. Status and non-environmental values are retained across runs. For Table 9, the one-decimal maximum was rounded directly during release preparation to avoid double rounding from the two-decimal percentages. All data comparisons were made using the published group or case keys. Supplementary Data 2 contains 462 week-day rows, 66 weekly summaries, 61 single-day rows (37 pathway and 24 dietary-exclusions-only), and 12 benchmark summaries. The README in this packaged copy uses the final Table 9 number and explains the cost-objective label.
