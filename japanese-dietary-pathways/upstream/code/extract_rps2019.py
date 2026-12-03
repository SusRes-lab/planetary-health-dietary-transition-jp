"""Extract 2019 Retail Price Survey (小売物価統計調査 動向編 年報) Table 1 annual average prices.

Source: e-Stat, 小売物価統計調査 年報 2019, 第1表「調査品目の月別価格及び年平均価格【県庁所在市及び人口15万以上の市】」,
files statInfId=000031936906 ... 000031936917 (food items 1001-2134). One sheet per item; the column
headed 平均 holds each city's 2019 annual average. The survey publishes no national figure, so the
item price used here is the unweighted mean over the cities that report the item (as in the 2015 work).

Usage: python3 extract_rps2019.py <xlrd path or ''> inputs/sources/rps2019 inputs/rps2019_items.csv
The packaged .xls files are the e-Stat downloads renamed rps2019_t1_<statInfId>.xls.
"""
import sys, re
if sys.argv[1]: sys.path.insert(0, sys.argv[1])
from pathlib import Path
import numpy as np, pandas as pd

SRC, OUT = Path(sys.argv[2]), Path(sys.argv[3])
rows = []
for f in sorted(SRC.glob('rps2019_t1_*.xls')):
    for sheet, s in pd.read_excel(f, sheet_name=None, header=None).items():
        hdr = s.iloc[8].tolist()
        def after(key):
            j = [i for i, v in enumerate(hdr) if str(v).strip() == key]
            if not j: return ''
            nxt = [str(v).strip() for v in hdr[j[0] + 1:] if pd.notna(v) and str(v).strip()]
            return nxt[0] if nxt and nxt[0] not in ('品目', '銘柄', '単位') else ''
        code = int(float(s.iat[7, [i for i, v in enumerate(s.iloc[7]) if pd.notna(v)][0]]))
        avg_col = [i for i, v in enumerate(s.iloc[11]) if str(v).strip() == '平均'][0]
        body = s.iloc[14:]   # one row per city; non-numeric entries (－, …) mean not surveyed there
        vals = pd.to_numeric(body.iloc[:, avg_col], errors='coerce')
        ok = vals.notna()
        first, last = body.index[ok][0] + 1, body.index[ok][-1] + 1
        col = ''
        n = avg_col + 1
        while n: n, r = divmod(n - 1, 26); col = chr(65 + r) + col
        rows.append(dict(code=code, name=after('品目'), spec=after('銘柄'), unit=after('単位'),
                         mean=vals[ok].mean(), median=vals[ok].median(), q10=vals[ok].quantile(.1),
                         q90=vals[ok].quantile(.9), n_cities=int(ok.sum()), file=f.name, sheet=sheet,
                         cells=f'{col}{first}:{col}{last}'))
df = pd.DataFrame(rows).sort_values('code')
assert df.code.is_unique and (df.n_cities > 0).all()
df.to_csv(OUT, index=False, encoding='utf-8')
print(OUT, len(df), 'items')
