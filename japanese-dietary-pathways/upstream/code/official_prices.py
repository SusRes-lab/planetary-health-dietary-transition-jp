"""Replace CPI/online-anchored prices with 2019 official sources.

1. Groups listed in inputs/rps_mapping.csv: 2019 Retail Price Survey (小売物価統計調査) city-mean
   annual price, converted to the factor table's sales unit (100 g or 100 mL) with the content stated
   in the item specification; several items in a group are averaged with equal weight. The survey has
   no household-age dimension, so the price is the same for every head-age column.
2. Group 97 その他の調味料: FIES 2019 expenditure on the condiments that NHNS files in this group, per
   household member per day, divided by NHNS 2019 national intake of the group (g/person/day).
   This is spending per gram of recorded intake: it absorbs dilution (granules -> liquid stock) and
   household waste, so the notebook must not divide it by (1 − loss) again. FIES covers home
   purchases only while NHNS intake includes meals away from home, so this is a lower bound; the
   notebook reports the at-home-share sensitivity.
3. Tea / coffee ready-to-drink part (brew.csv): RPS 茶飲料 (525 mL) and コーヒー飲料 (1000 mL) replace
   the CPI prices; the brewed/bottled split is recomputed from the same FIES expenditures.

Usage: python3 official_prices.py <xlrd path or ''> <inputs folder>
"""
import sys
if sys.argv[1]: sys.path.insert(0, sys.argv[1])
from pathlib import Path
import pandas as pd

I = Path(sys.argv[2])
rps = pd.read_csv(I / 'rps2019_items.csv').set_index('code')
mapping = pd.read_csv(I / 'rps_mapping.csv', dtype={'rps_codes': str, '每价格单位含量': str})
price = pd.read_csv(I / 'price.csv')
factor = pd.read_csv(I / 'factor.csv', dtype={'MEXT码': str})
AGES = ['All', '<=29', '30-39', '40-49', '50-59', '60-69', '70+']

def put(food, value, source, where, code, name, unit):
    for age in AGES:
        sel = (price['编号'] == food) & (price['户主年龄'] == age)
        assert sel.sum() == 1, (food, age)
        price.loc[sel, ['商品码', '代表商品', '销售单位', '价格', '价格来源', '位置', '补价锚点', '锚点差', '链接']] = [
            code, name, unit, value, source, where, None, None, None]

# 1. Retail Price Survey
for r in mapping.itertuples():
    codes = [int(c) for c in r.rps_codes.split()]; amount = [float(a) for a in r.每价格单位含量.split()]
    per100 = [rps.at[c, 'mean'] / a * 100 for c, a in zip(codes, amount)]
    value = sum(per100) / len(per100)
    where = '；'.join(f"{rps.at[c, 'file']} / {rps.at[c, 'sheet']}!{rps.at[c, 'cells']}（{rps.at[c, 'n_cities']}市均值）" for c in codes)
    names = '＋'.join(f"{rps.at[c, 'name']}（{rps.at[c, 'spec']}）" for c in codes)
    unit = '100mℓ' if r.含量单位 == 'mL' else '100g'
    put(r.编号, value, 'RPS2019城市均价', where, ' '.join(map(str, codes)), names, unit)
    f = factor['编号'] == r.编号
    factor.loc[f, ['商品码', '代表商品', '销售单位', '每单位量']] = [' '.join(map(str, codes)), names[:60], unit, 100.0]
    factor.loc[f, '说明'] = 'RPS2019：' + r.说明
    if r.编号 in (18, 23):           # cooked beans priced as eaten
        factor.loc[f, '出成率'] = 1.0
    if r.编号 == 24:
        factor.loc[f, '计量方法'] = '质量价'

# 2. Group 97 from FIES expenditure / NHNS intake
sh = pd.read_excel(I / 'sources' / '2019_a406.xls', sheet_name='二人', header=None)
label = sh.iloc[:, :9].fillna('').astype(str).agg(''.join, axis=1)
def row(name):
    hit = label[label.str.endswith(name)].index; assert len(hit) == 1, name; return hit[0]
ITEMS_97 = ['酢', 'ケチャップ', 'ドレッシング', 'カレールウ', '乾燥スープ', '風味調味料', 'ふりかけ', 'つゆ・たれ', '他の調味料']
rows = [row(n) for n in ITEMS_97]
spend = sum(float(sh.iat[r, 11]) for r in rows)              # column L: All households, yen/household/year
members = float(sh.iat[row('世帯人員(人)'), 11])
t9 = pd.read_csv(I / 'nhns_table9_2019_2017.csv')
grams = t9.query("year==2019 and codes=='97' and nutrient=='Energy'")['grams'].item()
per_g = spend / members / 365 / grams
where = (f"2019_a406.xls / 二人!L{'，L'.join(str(r + 1) for r in rows)}（{'、'.join(ITEMS_97)}）÷ 世帯人員 L{row('世帯人員(人)') + 1}"
         f" ÷ 365 ÷ NHNS 2019第9表97号克数 {grams} g")
put(97, per_g * 100, 'FIES支出÷NHNS摄入', where, '+'.join(ITEMS_97), '调味料支出÷记录摄入量', '100g')
f = factor['编号'] == 97
factor.loc[f, ['代表商品', '销售单位', '每单位量']] = ['调味料支出÷记录摄入量', '100g', 100.0]
factor.loc[f, '说明'] = 'FIES相关调味料人均日支出÷NHNS全国人均摄入克数；已含稀释与损耗，不再除以(1−损耗率)；仅含在家购买，偏低。'

# 3. Ready-to-drink tea and coffee
brew = pd.read_csv(I / 'brew.csv')
rtd = {89: (1915, 525.0), 90: (1923, 1000.0)}
for food, (code, ml) in rtd.items():
    per100 = rps.at[code, 'mean'] / ml * 100
    b = brew['编号'] == food
    brew.loc[b, '即饮日元每100mL'] = per100
    brew.loc[b, '估算即饮量'] = brew.loc[b, '全国即饮年支出'] / per100 * 100
    brewed = brew.loc[b & (brew['户主年龄'] == 'All'), '折算冲泡量'].sum()
    brew.loc[b, '冲泡份额'] = brewed / (brewed + brew.loc[b, '估算即饮量'].iloc[0])
    put(food, per100, 'RPS2019城市均价（即饮部分）',
        f"{rps.at[code, 'file']} / {rps.at[code, 'sheet']}!{rps.at[code, 'cells']}", str(code),
        f"{rps.at[code, 'name']}（{rps.at[code, 'spec']}）", '100mℓ')
price.to_csv(I / 'price.csv', index=False, encoding='utf-8')
factor.to_csv(I / 'factor.csv', index=False, encoding='utf-8')
brew.to_csv(I / 'brew.csv', index=False, encoding='utf-8')
print(price.query("户主年龄=='All'")[['编号', '食品', '价格', '销售单位', '价格来源']].to_string(index=False))
print('group 97 yen/g', round(per_g, 4), '; brew shares', brew.drop_duplicates('编号')[['编号', '冲泡份额', '即饮日元每100mL']].to_string(index=False))
