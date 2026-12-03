"""Extract NHNS Table 9 (food-group nutrient intake, both sexes, age 1+) for 2019 and 2017.

2019 is published rounded (1-2 decimals); 2017 is published unrounded on e-Stat.
Both years use the same 98 food groups and the 2015 (7th) Standard Tables of Food
Composition. Output: inputs/nhns_table9_2019_2017.csv, one row per (year, table row, nutrient).

Usage: python3 extract_nhns_table9.py <folder with 2019-9.xlsx and 2017-9.xlsx> <output csv>
"""
import re, sys
from pathlib import Path
import openpyxl
import pandas as pd

SRC = Path(sys.argv[1]); OUT = Path(sys.argv[2])
SHEETS = {2019: ('2019-9.xlsx', '9-1'), 2017: ('2017-9.xlsx', '103-1')}
# Excel column (1-based) -> nutrient name used in the notebook. Column 3 is grams.
COLS = {4: 'Energy', 5: 'Protein', 6: 'Total fat', 7: 'Saturated fat', 8: 'Monounsaturated fat',
        9: 'n-6 fatty acids', 10: 'n-3 fatty acids', 11: 'Cholesterol', 12: 'Carbohydrate',
        13: 'Dietary fiber', 14: 'Soluble fiber', 15: 'Insoluble fiber', 16: 'Vitamin A',
        17: 'Vitamin D', 18: 'Vitamin E', 19: 'Vitamin K', 20: 'Thiamin', 21: 'Riboflavin',
        22: 'Niacin equivalents', 23: 'Vitamin B6', 24: 'Vitamin B12', 25: 'Folate',
        26: 'Pantothenic acid', 27: 'Vitamin C', 28: 'Sodium', 30: 'Potassium', 31: 'Calcium',
        32: 'Magnesium', 33: 'Phosphorus', 34: 'Iron', 35: 'Zinc', 36: 'Copper'}
# Definitions that differ between the two years' columns (header text in the source).
DEF_2017 = {'Vitamin A': 'μgRE (2017) vs μgRAE (2019)', 'Niacin equivalents': 'niacin (2017) vs niacin equivalents (2019)',
            'Dietary fiber': 'total fiber definition differs (2019 total > soluble+insoluble)'}

def codes(text):
    out = []
    for part in re.split(r'[,，]', str(text).replace('～', '-').replace(' ', '')):
        if '-' in part:
            a, b = part.split('-'); out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out

def decimals(v):
    if isinstance(v, int): return 0
    s = repr(float(v))
    return 0 if s.endswith('.0') else len(s.split('.')[1])

rows = []
for year, (fname, sheet) in SHEETS.items():
    ws = openpyxl.load_workbook(SRC / fname, data_only=True)[sheet]
    for r in range(1, ws.max_row + 1):
        label, code, grams = (ws.cell(r, c).value for c in (1, 2, 3))
        if label is None or code is None or not isinstance(grams, (int, float)): continue
        if str(label).strip() in ('総量', '動物性食品', '植物性食品'): continue
        cs = codes(code)
        depth = len(str(label)) - len(str(label).lstrip('　'))
        for col, nut in COLS.items():
            v = ws.cell(r, col).value
            rows.append(dict(year=year, row=r, label=str(label).strip(), codes=' '.join(map(str, cs)),
                             is_leaf=len(cs) == 1 and not (depth == 0 and False), depth=depth,
                             grams=float(grams), nutrient=nut, value=float(v or 0), decimals=decimals(v or 0),
                             source_file=fname, sheet=sheet,
                             grams_cell=f'C{r}', nutrient_cell=f'{openpyxl.utils.get_column_letter(col)}{r}',
                             definition_note=DEF_2017.get(nut, '')))
df = pd.DataFrame(rows)
# A row is a leaf (one of the 98 groups) when it names exactly one food code. Single-code rows
# that are also top-level categories (e.g. 砂糖・甘味料類=17, 卵類=70) are both leaf and category.
df['is_leaf'] = df['codes'].str.split().str.len() == 1
df['is_category'] = df['depth'] == 0
assert df.query('is_leaf').groupby('year')['codes'].nunique().eq(98).all()
df.to_csv(OUT, index=False, encoding='utf-8')
print(OUT, len(df))
