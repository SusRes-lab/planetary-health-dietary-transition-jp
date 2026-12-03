# Reconstructing the annual nutrition indices

From the repository root run:

```sh
python annual_reference/reproduce.py --output outputs/annual_reference
```

The script reads the original NHNS Table 1 group means and participant counts in `upstream/data/official/nhns` and the MHLW dietary reference values in `dri_2025.csv`. It rebuilds the indices plotted in Fig. 1d–f for all 108 survey-year, age and sex combinations, including 2011–2018. It writes the reference-mixture weights, nutrient intakes with age-matched reference values and individual group-level ratios, annual scores and the 14 Fig. 1e mean/SD contrasts. It checks all six plotted indices per group-year and the published contrast means, SDs and sample sizes against the separate figure inputs in `baseline/data`. The same annual results also supply the age-ranking comparison in the note to Supplementary Table 1.

The DRI file gives moderate-activity reference energy and 22 nutrient thresholds at the original DRI ages (18–29, 30–49, 50–64, 65–74 and 75+), by sex. An optional extractor rebuilds the file from the ministerial notice for the 2025 DRIs. Save the HTML from the link and run the command below with Python and lxml. The script selects the columns used in the study, including adequate intake for potassium and the menstruating female iron RDA at ages 18–49. [MHLW notice, including the 2024 amendment for the 2025 DRIs](https://www.mhlw.go.jp/web/t_doc?dataId=78ab4652&dataType=0) · [2025 DRI report](https://www.mhlw.go.jp/stf/newpage_44138.html)

```sh
python annual_reference/extract_dri.py dri_notice.html dri_2025_checked.csv
```

NHNS ages 20–29, 30–39, 40–49 and 50–59 each fall within one DRI band. For the 70+ group, each sex-year’s 75+ participant count determines the weight of the 75+ DRI. All remaining 70+ participants receive the 65–74 DRI. In 2017–2019 the separate 65–74 count also determines the number aged 65–69, by subtracting the number aged 70–74. For 2011–2016 that 65–74 count is unavailable, so the two five-year halves of the 60–69 group receive equal weight. These weights reproduce the group references used in the analysis. The NHNS Table 1 count row spans three measurement columns and some workbooks center the count in the middle column.

The QI averages 22 energy-adjusted intake/reference ratios. NBS applies an upper cap of one to these same component ratios before averaging and multiplying by 100. DI averages the ratios for fat, saturated fat, sodium and cholesterol. The fat limits are 30% and 7% of reference energy, converted using 9 kcal/g. The sex-specific salt goals are converted to mg sodium with 2.54 g salt per g sodium, and the study cholesterol reference is 300 mg/day. Energy adequacy itself is the observed/reference energy ratio. Nutrient contrast SDs describe variation across group-year means.
