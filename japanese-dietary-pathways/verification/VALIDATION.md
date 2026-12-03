# Reproduction checks

Run `python reproduce.py --out output` with Python 3.12.7.

| Check | Result |
|---|---|
| Figure and table data | 41 regenerated CSV files match the reference values at the documented precision. |
| Data S1 | 30,131 cells across 43 worksheets match the source CSVs. The means and ranges in Tables S4 and S6 match the group data. |
| Data S2 | Four worksheets match the archived menu records. Across 108 group–pathway combinations, 37 had a feasible single-day menu and 66 had a feasible week. Thirteen single-day runs ended with unresolved feasibility. |
| Recipe inputs | Nutrients, food-group quantities and Food Guide servings were rebuilt for 406 recipes. |
| Solver | A new seven-day feasibility check reproduces the result for the vegan pathway in women aged 20–29 under the food-group constraints. |

The public workflow uses archived menu solutions. See [inventory inputs](../inventory/README.md) and [menu optimization](../menu/README.md) to run the models with licensed environmental data.
