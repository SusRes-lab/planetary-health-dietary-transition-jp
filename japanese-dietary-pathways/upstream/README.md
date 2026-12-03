# Survey intake and retail ingredient prices

The public data include the Japanese National Health and Nutrition Survey (NHNS) adult statistical tables for both sexes, 2011–2019, and the 2017 and 2019 food-group nutrient contribution tables. The 2019 price files comprise Family Income and Expenditure Survey (FIES) Table 4-6 and the 12 food files from the Retail Price Survey annual Table 1. They contain published summary statistics. Their Japanese headings and original worksheet cells are preserved. The associated official publications and links are in the root SOURCES.md.

From the package root, run the following commands.

```sh
python upstream/reproduce.py --out output/upstream
python upstream/rebuild_prices.py --out output/prices
```

The first command extracts the 98 food categories, nutrient means and the 14 components used in the three-color chart. In years reporting 70–79 and ≥80 separately the means are combined with the corresponding survey counts. The output contains 10,584 category means and 1,512 plotted food-component means. It reconstructs 12 baseline costs, the 2019 nutrient components, QI, DI and NBS, and compares the numbers with the data used in Figures 1 and 3. The companion annual_reference module extends the score calculation to all nine years.

The second command reads the original government workbooks and writes regenerated intermediate files, including the winning sales-unit prices, national retail price summaries and NHNS Table 9 values. It checks all 686 age-specific/national rows for the 98 categories. Six hundred sixty-five price rows are drawn from FIES or RPS, including grouped products and beverage conversions. Fourteen rows apply the historical dairy proxy 206.2225 × 99.7 / 118.5. Its base quote is an archived input with incomplete source provenance. Whale meat has no retail unit price in this model. Intake of whale meat is retained for nutrition, and the 97 priced categories contribute to each baseline cost. The missing price affects men aged 60–69 (0.5 g/day) and ≥70 (about 0.03 g/day). The equal-price proxy and the per-category losses, yields, seafood edible fractions and brewed-beverage mixture assumptions are in data/.

For traceability, original preprocessing scripts retain Japanese survey labels and the Chinese column headers of the authors’ source tables. The generated intake, nutrient, score and cost tables use English columns. All paths are local to the package or a user-selected output folder.

The release copies omit optional Excel metadata containing local absolute paths. Worksheet contents and source identifiers are preserved.
