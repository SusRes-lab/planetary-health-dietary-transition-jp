"""Price per gram of cooked noodles for NHNS groups 6 (うどん，中華めん類) and 10 (そば・加工品).

NHNS records these groups as eaten (2019 table 9: 130 and 127 kcal/100 g; raw noodles are 250-270,
dried 333-344). FIES sells them in several states inside one item, so each FIES item gets a
cooked-weight yield (cooked g per purchased g):

* Cooking weight-change rates, MEXT Standard Tables of Food Composition 2015 (7th rev.), 重量変化率表:
  うどん 生→ゆで 1.80, 干しうどん 2.40, そうめん・ひやむぎ 2.70, 中華めん 生→ゆで 1.90,
  干し中華めん 2.50, そば 生→ゆで 1.90, 干しそば 2.60, マカロニ・スパゲッティ 2.20.
  https://www.mext.go.jp/component/a_menu/science/detail/__icsFiles/afieldfile/2015/12/24/1365334_1-0102.pdf
* Steamed Chinese noodles are eaten as bought (yield 1). Their weight per gram of raw-equivalent
  noodle follows from MEXT 2020 water content (raw 33.0%, steamed 57.4%): 0.670/0.426 = 1.573.
* Mix of states within FIES 生うどん・そば and 中華麺: 2016 production of fresh noodles by state,
  wheat-flour input (t), 麺業新聞 2017-10-18 as tabulated by 木下製粉 (flour.co.jp/news/article/592);
  the components sum to the published total 652,131 t (生うどん 19,958 is recovered from that total).
  Flour input is proportional to raw-equivalent noodle mass, so purchased mass = raw-equivalent ×
  (1 for raw, cooking rate for boiled, 1.573 for steamed) and cooked mass = raw-equivalent × cooking
  rate (or 1.573 for steamed, eaten as bought). Production also serves restaurants, so the retail
  mix may differ; the notebook keeps an all-raw sensitivity (the previous assumption).
* FIES 乾うどん・そば mixes dried udon, soba and somen: mean of 2.40, 2.60, 2.70.

Group 6 pools FIES 生うどん・そば, 乾うどん・そば and 中華麺; group 10 pools 生うどん・そば and 乾うどん・そば.
Price per 100 g cooked = sum(expenditure) / sum(quantity × yield) × 100, by household-head age.

Usage: python3 noodle_prices.py <xlrd path or ''> <inputs folder>
"""
import sys
if sys.argv[1]: sys.path.insert(0, sys.argv[1])
from pathlib import Path
import pandas as pd

I = Path(sys.argv[2])
RATE = {'うどん': 1.80, '干しうどん': 2.40, 'そうめん': 2.70, '中華めん': 1.90, '干し中華めん': 2.50,
        'そば': 1.90, '干しそば': 2.60, 'スパゲッティ': 2.20}
STEAMED = (1 - 0.330) / (1 - 0.574)
FLOUR_2016 = {'生うどん': 19958, 'ゆでうどん': 193236, '生そば': 17464, 'ゆでそば': 61069,
              '生中華': 173703, 'ゆで中華': 72250, '蒸し中華': 98580}

def mix(parts):   # parts: (flour t, purchased per raw-equivalent, cooked per raw-equivalent)
    return sum(f * c for f, p, c in parts) / sum(f * p for f, p, c in parts)
F = FLOUR_2016
yields = {
    '生うどん・そば': mix([(F['生うどん'], 1, RATE['うどん']), (F['ゆでうどん'], RATE['うどん'], RATE['うどん']),
                        (F['生そば'], 1, RATE['そば']), (F['ゆでそば'], RATE['そば'], RATE['そば'])]),
    '乾うどん・そば': (RATE['干しうどん'] + RATE['干しそば'] + RATE['そうめん']) / 3,
    '中華麺': mix([(F['生中華'], 1, RATE['中華めん']), (F['ゆで中華'], RATE['中華めん'], RATE['中華めん']),
                (F['蒸し中華'], STEAMED, STEAMED)]),
}
all_raw = {'生うどん・そば': (RATE['うどん'] + RATE['そば']) / 2, '乾うどん・そば': yields['乾うどん・そば'],
           '中華麺': RATE['中華めん']}
GROUPS = {6: ['生うどん・そば', '乾うどん・そば', '中華麺'], 10: ['生うどん・そば', '乾うどん・そば']}

sh = pd.read_excel(I / 'sources' / '2019_a406.xls', sheet_name='二人', header=None)
label = sh.iloc[:, :9].fillna('').astype(str).agg(''.join, axis=1)
def row(name):
    hit = label[label.str.endswith(name)].index; assert len(hit) == 1, name; return hit[0]
COLS = {'All': 'LM', '<=29': 'PQ', '30-39': 'TU', '40-49': 'XY', '50-59': ['AB', 'AC'],
        '60-69': ['AF', 'AG'], '70+': ['AJ', 'AK']}
def idx(col):
    n = 0
    for ch in col: n = n * 26 + ord(ch) - 64
    return n - 1

price = pd.read_csv(I / 'price.csv'); factor = pd.read_csv(I / 'factor.csv', dtype={'MEXT码': str})
rows = []
for food, items in GROUPS.items():
    rr = {n: row(n) for n in items}
    for age, (e, q) in COLS.items():
        exp = sum(float(sh.iat[r, idx(e)]) for r in rr.values())
        cooked = {k: float(sh.iat[r, idx(q)]) * yields[k] for k, r in rr.items()}
        raw = sum(float(sh.iat[r, idx(q)]) * all_raw[k] for k, r in rr.items())
        value = exp / sum(cooked.values()) * 100
        sel = (price['编号'] == food) & (price['户主年龄'] == age); assert sel.sum() == 1
        where = '；'.join(f'{n} {e}{r + 1}/{q}{r + 1}' for n, r in rr.items())
        price.loc[sel, ['商品码', '代表商品', '销售单位', '价格', '价格来源', '位置', '补价锚点', '锚点差', '链接']] = [
            '130+131' + ('+133' if food == 6 else ''), '＋'.join(items) + '（熟重）', '100g', value,
            'FIES数量加权（熟重）', f'2019_a406.xls / 二人!{where}', None, None, None]
        rows.append(dict(编号=food, 户主年龄=age, 熟重价每100g=value, 全按生面每100g=exp / raw * 100,
                         全按生面比=(exp / raw * 100) / value))
    f = factor['编号'] == food
    factor.loc[f, ['代表商品', '销售单位', '每单位量', '出成率']] = ['＋'.join(items) + '（熟重）', '100g', 100.0, 1.0]
    factor.loc[f, '说明'] = '价格已按FIES各品目购入量×熟重倍率折成每100g熟面（生面占比据2016生面类生产量，倍率据成分表七訂重量変化率），出成率记为1。'
f8 = factor['编号'] == 8
factor.loc[f8, '出成率'] = RATE['スパゲッティ']
factor.loc[f8, '说明'] = '干意面按成分表七訂重量変化率2.20换成熟重。'
price.to_csv(I / 'price.csv', index=False, encoding='utf-8')
factor.to_csv(I / 'factor.csv', index=False, encoding='utf-8')
y = pd.DataFrame([dict(FIES品目=k, 熟重倍率=v, 全按生面倍率=all_raw[k]) for k, v in yields.items()])
out = pd.DataFrame(rows)
y.to_csv(I / 'noodle_yields.csv', index=False, encoding='utf-8')
out.to_csv(I / 'noodle_prices.csv', index=False, encoding='utf-8')
print(y.round(3).to_string(index=False)); print(out.round(2).to_string(index=False))
