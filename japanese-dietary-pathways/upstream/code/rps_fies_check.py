"""Compare 2019 FIES unit values (all two-or-more-person households) with 2019 RPS city-mean prices for
items present in both, per 100 g or 100 mL. Writes inputs/rps_fies_calibration.csv. The median ratio
is used as a sensitivity factor for RPS-priced groups (RPS excludes short sales and fixes brands).
"""
import sys
from pathlib import Path
import pandas as pd
I = Path(sys.argv[1])
rps = pd.read_csv(I / 'rps2019_items.csv').set_index('code')
price = pd.read_csv(I / 'price.csv').query("户主年龄=='All' and 价格来源=='FIES原价'").set_index('编号')
fac = pd.read_csv(I / 'factor.csv').set_index('编号')
# NHNS group -> (RPS codes, content per RPS price unit in g or mL); FIES price per factor unit
PAIRS = {30: ([1401], [1000]), 27: ([1402], [1000]), 34: ([1403], [1000]), 14: ([1412], [1000]), 13: ([1411], [1000]),
         15: ([1413], [1000]), 32: ([1414], [1000]), 26: ([1415], [1000]), 33: ([1417], [1000]), 31: ([1434], [1000]),
         25: ([1436], [1000]), 28: ([1437], [1000]), 39: ([1571], [1000]), 41: ([1581], [1000]), 40: ([1511], [1000]),
         42: ([1501, 1502], [1000, 1000]), 71: ([1303], [1000]), 78: ([1601], [1000]), 72: ([1331], [100]),
         76: ([1321], [200]), 77: ([1602], [1000]), 17: ([1632], [1000]), 94: ([1611], [1000]), 93: ([1621], [1000]),
         96: ([1631], [750]), 92: ([1641], [500]), 95: ([1643], [450]), 44: ([1644], [150]), 70: ([1341], [610]),
         4: ([1021], [1000]), 63: ([1252], [100]), 65: ([1221], [100]), 86: ([2003], [2000]), 47: ([1462], [100]),
         62: ([1211, 1212], [100, 100]), 61: ([1201, 1203], [100, 100]), 46: ([1438, 1442, 1443], [1000, 1000, 1000])}
rows = []
for food, (codes, amt) in PAIRS.items():
    r = price.loc[food]; f = fac.loc[food]
    fies = r['价格'] / f['每单位量'] * 100
    rp = sum(rps.at[c, 'mean'] / a * 100 for c, a in zip(codes, amt)) / len(codes)
    rows.append(dict(编号=food, 食品=r['食品'], FIES商品=r['代表商品'], FIES每100=fies,
                     RPS品目='＋'.join(rps.loc[codes, 'name']), RPS每100=rp, 比值=fies / rp))
df = pd.DataFrame(rows)
df.to_csv(I / 'rps_fies_calibration.csv', index=False, encoding='utf-8')
print(df.round(3).to_string(index=False))
print('n', len(df), 'median FIES/RPS', round(df['比值'].median(), 3), 'IQR', df['比值'].quantile([.25, .75]).round(3).tolist(),
      'geo-mean', round(float(df['比值'].prod() ** (1 / len(df))), 3))
