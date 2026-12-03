# Dietary transition pathways toward planetary health grounded in Japanese diet

Run the commands below from this directory.

## Find the data behind a figure or table

| Paper item | Files |
|---|---|
| Figures 1–4, Figures S1–S7, Tables S1–S10 | [Figure and table index](FIGURE_TABLE_INDEX.csv) lists source CSVs, upstream inputs, code, commands, units and Data S1 worksheet names. |
| Data S1 | [Source-data workbook](Supplementary_Data_1_source_data.xlsx), with an index and 43 data sheets. |
| Data S2 | [Menu workbook](menu/Supplementary_Data_2_menus.xlsx), with one-day selections, seven-day dish rotations, weekly outcomes and the 2019 benchmark. |
| Table 1 | [Food replacement rules](publication/tables/Table_1_pathways.csv), [coded rules](scenario/inputs/scenario_rules.csv) and [basket construction](scenario/code/baskets.py). |
| Tables S4 and S6 | The [published summary tables](publication/tables/) report means and ranges across 12 equally weighted groups. Data S1 sheets “ST4 NBS” and “ST6 group PIF” give the underlying group values. |
| Main figure artwork | [Editable SVGs and PNG exports](publication/figures/) for Figures 1–4. |

## Run the public analysis

Tested with Python 3.12.7. Install the pinned packages in an isolated environment.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python reproduce.py --out output
```

On Windows activate the environment with `.venv\Scripts\activate`. After installation, the public workflow runs on local files. It reconstructs dietary intakes, prices, scores, pathway results and figure data. It also replays the archived menu results, runs one new feasibility case, and verifies both data workbooks and the summaries in Tables S4 and S6. Use the commands in the index to run individual modules.

| Module | Contents |
|---|---|
| [upstream](upstream/README.md) and [annual_reference](annual_reference/README.md) | NHNS food and nutrient data, retail price calculations, dietary references and nutrition scores. |
| [baseline](baseline/README.md) | Group-specific diets and costs, environmental footprints and reference budgets for Figures 1 and 2. |
| [scenario](scenario/README.md) | Nine dietary pathways, health risk estimates, environmental and cost outcomes, and sensitivity analyses for Figure 3. |
| [menu](menu/README.md) | Inputs for 406 recipes, separate one-day and seven-day feasibility records for all 108 group–pathway combinations, and optimization code for Figure 4. |
| [inventory](inventory/README.md) | Procedure for rebuilding the product-level environmental coefficients with authorized access to the inventory databases. |

## Reproduction scope

The public environmental tables give the aggregate footprints and shares at the documented release precision. Product-level environmental calculations and a new all-constraint optimization require locally obtained IDEA and ecoinvent inputs. [Data sources and access](SOURCES.md) lists provider links. The public workflow reproduces the reported menus from the archived solver records. An independent time-limited solve may return different menus. [Verification](verification/VALIDATION.md) describes the numerical checks and [SHA256SUMS.txt](SHA256SUMS.txt) identifies the distributed files.
