"""Quantity-weighted FIES prices for NHNS groups that span several FIES items with quantities.

  7  即席中華めん  = 即席麺 + カップ麺 (NHNS records instant noodles at dry weight, ~428 kcal/100g)
  87 ビール       = ビール + 発泡酒・ビール風アルコール飲料 (NHNS ビール includes happoshu)
  88 洋酒・その他 = 焼酎 + ウイスキー + ワイン + チューハイ・カクテル
FIES 2019 Table 4-6 (two-or-more-person households, by age of household head) reports expenditure
and purchase quantity for each item, so the group unit value is sum(expenditure) / sum(quantity).
他の酒 has no quantity and is left out (2.6% of the 88-group spend).

Usage: python3 fies_weighted_groups.py <xlrd path or ''> <2019_a406.xls> <inputs/price.csv>
"""
import sys
if sys.argv[1]: sys.path.insert(0, sys.argv[1])
import pandas as pd

A406, PRICE = sys.argv[2], sys.argv[3]
sh = pd.read_excel(A406, sheet_name='二人', header=None)
# age -> (expenditure, quantity, price) column letters, as used elsewhere in price.csv
COLS = {'All': 'LMN', '<=29': 'PQR', '30-39': 'TUV', '40-49': 'XYZ', '50-59': ['AB', 'AC', 'AD'],
        '60-69': ['AF', 'AG', 'AH'], '70+': ['AJ', 'AK', 'AL']}
def idx(col):
    n = 0
    for ch in col: n = n * 26 + ord(ch) - 64
    return n - 1
label = sh.iloc[:, :9].fillna('').astype(str).agg(''.join, axis=1)
def row(name):
    hit = label[label.str.endswith(name)].index
    assert len(hit) == 1, name
    return hit[0]
GROUPS = {
    7: dict(items=['即席麺', 'カップ麺'], unit='100g', per=100.0,                          # quantity in g
             code='132+135', name='即席麺＋カップ麺（数量加权）'),
    87: dict(items=['ビール', '発泡酒・ビール風アルコール飲料'], unit='1ℓ', per=1.0,        # FIES quantity in L
             code='3X4+3X7', name='ビール＋発泡酒・ビール風（数量加权）'),
    88: dict(items=['焼酎', 'ウイスキー', 'ワイン', 'チューハイ・カクテル'], unit='100mℓ', per=100.0,  # quantity in mL
             code='3X3+3X5+3X9+3X8', name='焼酎＋ウイスキー＋ワイン＋チューハイ（数量加权）'),
}
price = pd.read_csv(PRICE)
for food, g in GROUPS.items():
    rows = [row(n) for n in g['items']]
    for age, (e, q, p) in COLS.items():
        exp = sum(float(sh.iat[r, idx(e)]) for r in rows)
        qty = sum(float(sh.iat[r, idx(q)]) for r in rows)
        # check each item's published price equals its own expenditure/quantity
        for r in rows:
            own = float(sh.iat[r, idx(e)]) / float(sh.iat[r, idx(q)]) * g['per']
            assert abs(own - float(sh.iat[r, idx(p)])) / own < 0.01, (food, age, r)
        cells = '；'.join(f'{e}{r+1}/{q}{r+1}' for r in rows)
        sel = (price['编号'] == food) & (price['户主年龄'] == age)
        assert sel.sum() == 1
        price.loc[sel, ['商品码', '代表商品', '销售单位', '价格', '价格来源', '位置', '补价锚点', '锚点差', '链接']] = [
            g['code'], g['name'], g['unit'], exp / qty * g['per'], 'FIES数量加权',
            f'2019_a406.xls / 二人!支出/数量 {cells}', None, None, None]
price.to_csv(PRICE, index=False, encoding='utf-8')
print(price[price['编号'].isin(GROUPS)][['编号', '户主年龄', '价格', '销售单位']].to_string(index=False))
