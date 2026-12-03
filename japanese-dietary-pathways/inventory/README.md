# Recalculate environmental inventories locally

This optional pipeline goes from licensed inventory files to the environmental inputs for Fig. 2, the historical diagnostic in Supplementary Fig. 7 and the 2019 baseline in Supplementary Table 10. The public source-data routines elsewhere in the release can redraw those items without the databases. The code in this directory includes the category mapping, physical conversions, food quantities and allocation formulas. It writes the resulting inventory, private food-level coefficients and detailed intermediate files to a directory outside the release.

## Inputs

- **IDEA 3.4 English version.** Supply the directory containing `AIST-IDEA_v3.4_EnglishVersion.xlsx` and the unpacked `AIST-IDEA_v3.4_Manual` folder with its unit-process workbooks and conversion-factor appendix. The environmental mapping uses 2019 NHNS edible food quantities, food-state and refuse conversions, brewing assumptions, retail household losses, and the central food-category product mapping. The matrix step reads 9,153 process workbooks and corrects the crop-to-water phosphorus conversion in the entries identified by the manual/formula audit.
- **IDEA 3.5 Japanese standard workbook.** Supply the file containing `LCIデータ`, `LCIA結果_EF31` and `LCIA係数_EF31` for the historical EF3.1 comparison.
- **ecoinvent 3.12 cutoff unit-process model (Cutoff, U).** The mineral-fertilizer origin adjustment uses two user-generated CSVs: `eco312_crop_exchanges.csv` and `eco312_provider_ids.csv`. Keep domestic and imported supply-model boundaries and the licensed openLCA database version consistent with the study. The included SQL selects the relevant crop, market, feed and soybean processing exchanges plus the provider-ID lookup. Use your own local working copy of the openLCA Derby database. The supplied SELECT queries and Java reader can export the two files. Detailed ecoinvent exchanges, original IDEA product coefficients, the background supply matrix, and food-level intensity coefficients are generated locally.
- **Public files in `public_inputs/`.** The 98-food conversion/mapping inputs include household edible losses (MAFF 2014), prepared-to-retail factors and brewing weights, NHNS 2019/2017 energy values, 2019 baseline quantities, and Gebara et al. (2025) reference budgets. The historical phosphorus diagnostic has separate nutrient density and dietary quantity files. The Japan Customs 2019 heading extract preserves relevant import masses in tonnes, keyed by country and HS heading. The MAFF oil-production extract gives the six annual soybean totals from the 2019 sheet, column AE (rows 6, 13, 42, 49, 78 and 85), used in the soy oil/meal co-product calculation. All public CSV inputs are free of underlying inventory exchange values.

## Commands from the release root

Python packages: NumPy, pandas, SciPy, openpyxl and lxml. Tested with Python 3.12, NumPy 1.26.4, pandas 2.2.2, SciPy 1.13.1 and openpyxl 3.1.0. Supply writable paths external to the public repository for `WORK` and `ECO_EXPORTS`.

```sh
WORK=/local/private/food-inventory-run
IDEA34=/local/licensed/idea-3.4-english
IDEA35=/local/licensed/idea-3.5-japanese.xlsx
ECO_EXPORTS=/local/private/eco312-exports
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1

python inventory/run.py matrix --work "$WORK" --idea34 "$IDEA34"
python inventory/run.py footprints --work "$WORK" --idea34 "$IDEA34"
python inventory/run.py origin-p --work "$WORK" --idea34 "$IDEA34" --eco312 "$ECO_EXPORTS"
python inventory/run.py diagnostic --work "$WORK" --idea34 "$IDEA34" --idea35 "$IDEA35"
```

The first three commands form a dependency chain. The diagnostic reads the licensed workbooks directly. An equivalent combined command is `python inventory/run.py all --work "$WORK" --idea34 "$IDEA34" --idea35 "$IDEA35" --eco312 "$ECO_EXPORTS"`. To build both model inputs from these results and use them:

```sh
python inventory/run.py solver-factors --work "$WORK"
python scenario/code/build.py --licensed-coefficients "$WORK/private/scenario_factors.csv" --out "$WORK/scenario-rerun"
MENU_FACTORS="$WORK/private/menu_factors.csv" MENU_OUT="$WORK/menu-smoke" python menu/solver/smoke_solver.py
```

The factor files contain the same 98 rows and four values per row. The menu file uses `food_id,GHG,Land,Water,P_origin`; the scenario file uses `id,GHG_kg,cropland_m2yr,bluewater_m3,P_g`. Units per edible gram of the corresponding food are kg CO₂e including land-use change, m²·year cropland, m³ blue water and g mineral phosphorus. The assembler selects the central JPN product mapping and the `identified_feed` phosphorus case. No per-kilogram scaling is needed at this handoff. The scenario program applies its beverage ID 99 mapping internally.

### Optional SQL extraction

Use a JDK compatible with your openLCA Derby distribution, with its Derby and derbyshared driver JARs on the classpath. `DERBY_LIB` below is the directory containing those driver JARs. The `ReadEco` program opens an existing local database and runs the supplied SELECT. Work on a local copy closed by other applications.

```sh
mkdir -p "$ECO_EXPORTS/classes"
javac -d "$ECO_EXPORTS/classes" inventory/queries/ReadEco.java
java -cp "$ECO_EXPORTS/classes:$DERBY_LIB/*" ReadEco "$DERBY_DB_COPY" "$(cat inventory/queries/crop_exchanges.sql)" > "$ECO_EXPORTS/eco312_crop_exchanges.csv"
java -cp "$ECO_EXPORTS/classes:$DERBY_LIB/*" ReadEco "$DERBY_DB_COPY" "$(cat inventory/queries/provider_ids.sql)" > "$ECO_EXPORTS/eco312_provider_ids.csv"
```

The example uses the POSIX Java classpath separator. Derby may create lock and diagnostic files in its working database copy.

## Outputs and interpretation

| Item | Dependency and output in the external work directory |
|---|---|
| Fig. 2a | `panel_sources/Figure_2_panel_a_group_totals_and_ratios.csv`, including group-wise footprints and the reference-ring denominators. The main mineral P total, `Pfert_primary`, uses the import-origin and identified-feed calculation. |
| Fig. 2b–e | `panel_sources/Figure_2_panels_b-e_food_group_shares_pct.csv`. The mineral P food-group breakdown uses the IDEA supply-chain trace. |
| Fig. 2f | `panel_sources/Figure_2_panel_f_decomposition.csv`, the quantity/composition decomposition for GHG and IDEA-trace mineral P. `Figure_2_ring_references.csv` supplies the central ring values. |
| Supplementary Fig. 7 | `diagnostic/phosphorus_sos_by_group.csv` and `diagnostic/phosphorus_ef31_crosscheck.csv` supply the original IDEA 3.4 unspecified-water P and the IDEA 3.5 EF3.1 comparison. The maize cross-version substitution is explicit in `code/diagnostic35.py`. These are earlier diagnostic diets. |
| Supplementary Table 10 | `panel_sources/Supplementary_Table_10.csv` gives paired original and corrected 2019 baseline total P to unspecified water (g P per person per day), by age and sex. This is a separate endpoint from mineral phosphorus fertilizer use in Fig. 2. |
| Licensed solver input | `private/food_group_coefficients_private.csv` and `private/importP_g_per_g.csv` can be passed to the menu factor assembler shown above. The mineral P case used by the solver is `identified_feed`. |

Local verification rebuilt the supply matrix (9,153 × 9,153, 455,052 nonzero entries), including the 102 direct crop-process corrections, with both licensed IDEA versions. The four full-precision Fig. 2 data files agreed with the plotting archive within 4.2 × 10⁻¹³ in their native units. The 12 group rows for Supplementary Table 10 agreed within 1.2 × 10⁻¹² g P per day. Both Supplementary Fig. 7 group-level diagnostic files agreed at every value. The 98-food origin-adjusted P file reproduced all 12 modeled columns within 4.1 × 10⁻¹⁶ g P/g food. The study’s public source data use the publication precision documented in the relevant modules.
