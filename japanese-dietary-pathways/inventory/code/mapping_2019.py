"""Map NHNS foods to IDEA products using preparation yields and edible shares.

Tea and coffee use separate brewed and ready-to-drink shares. Fishery products
use whole-fish yields (MEXT/FAO FTP 309). Each component gives the product
code, unit, and central, low and high product quantities per kg of consumed
food before household loss.
"""
from pathlib import Path
from settings import WORK, MATRIX, PUBLIC, idea_root
import pandas as pd
from food_product_mapping import C as BASE_MAPPING

P1 = PUBLIC
E = lambda r: 1 / (1 - r)
# Product matches and edible yields for five food groups.
PRODUCT_MATCHES = {44: ('093129000pJPN', 'kg', 1, 1, 1, 'IDEA examples explicitly include jam and marmalade; replaces canned-fruit proxy'),
            46: ('012400000mJPN', 'kg', E(.125), E(.06), E(.20), 'cultivated-mushroom aggregate including shiitake; MEXT median refuse 12.5% (6-20%)'),
            53: ('032100000mJPN', 'kg', E(.70), E(.60), E(.75), 'full shellfish aggregate (scallop, oyster, clam); MEXT shellfish median refuse 70% (60-75%)'),
            57: ('092100000mJPN', 'kg', 1, 1, 1, 'full canned-fish aggregate incl. tuna and mackerel'),
            73: ('091419000pJPN', 'kg', 1, 1, 1, 'IDEA examples explicitly include fermented milk/yogurt')}


def part1_tables():
    factor = pd.read_csv(P1 / 'factor.csv').set_index('编号')
    loss = pd.read_csv(P1 / 'loss.csv').set_index('编号')
    brew = pd.read_csv(P1 / 'brew.csv')
    t9 = pd.read_csv(P1 / 'nhns_food_energy.csv', dtype={'codes': str})
    return factor, loss, brew, t9


def energy_density_2019(t9, fid):
    for year in (2019, 2017):  # groups 69 and 80 have 0 g in 2019; Part 1 also falls back to 2017
        r = t9[(t9.year == year) & (t9.codes == str(fid)) & (t9.nutrient == 'Energy')]
        assert len(r) == 1, (fid, year, len(r))
        r = r.iloc[0]
        if float(r.grams) > 0:
            return float(r.value) / float(r.grams)  # kcal per g
    raise ValueError(fid)


def build_components():
    factor, loss, brew, t9 = part1_tables()
    C, notes = {}, {}
    for fid in range(1, 99):
        m, cls, comps, basis = BASE_MAPPING[fid]
        note = 'Base product mapping'
        if fid in PRODUCT_MATCHES:
            code, unit, c, lo, hi, why = PRODUCT_MATCHES[fid]
            comps = [(code, unit, c, lo, hi)]; basis = why; note = why
        f = factor.loc[fid]
        if fid in (1, 8):
            y = float(f['出成率']); code, unit, c, lo, hi = comps[0]
            new = 1 / y
            comps = [(code, unit, new, min(lo, new), max(hi, new))]
            note = f'Cooking yield {y} from factor.csv (base yield {1/c:.2f})'
        elif m == 'REFUSE' and float(f['初始可食率']) < 1 and pd.notna(f.get('MEXT码')):
            ed = float(f['初始可食率']); code, unit, c, lo, hi = comps[0]
            new = 1 / ed
            comps = [(code, unit, new, min(lo, new, c), max(hi, new, c))]
            if abs(new - c) > 1e-9:
                note = f'Edible share {ed} from factor.csv (MEXT {int(f["MEXT码"])}), with base share {1/c:.3f} included in the range'
            else:
                note = f'Edible share {ed} from factor.csv'
        C[fid] = (m, cls, comps, basis)
        notes[fid] = note

    # Tea (89): brewed leaves (green / black / other) + ready-to-drink tea beverage.
    b = brew[(brew['编号'] == 89) & (brew['户主年龄'] == 'All')].set_index('商品')
    s = float(b['冲泡份额'].iloc[0])
    leaf = {k: float(b.at[k, '干品内部权重']) / float(b.at[k, '冲泡得率']) for k in b.index}  # g dry per g liquid
    green = leaf['緑茶'] + leaf['他の茶葉']   # other tea leaves represented by green tea (class C)
    black = leaf['紅茶']
    rtd = 1 - s
    lo_rtd, hi_rtd = rtd * .5, min(1, rtd * 1.5)
    C[89] = ('MIX', 'B', [('103112000pJPN', 'kg', s * green, (1 - lo_rtd) * green, (1 - hi_rtd) * green),
                          ('103113000pJPN', 'kg', s * black, (1 - lo_rtd) * black, (1 - hi_rtd) * black),
                          ('101114000pJPN', 'L', rtd, lo_rtd, hi_rtd)],
             f'tea: brewed share {s:.3f} (Part 1 brew.csv); leaf per g liquid green {leaf["緑茶"]:.4f}, black {leaf["紅茶"]:.4f}, '
             f'other {leaf["他の茶葉"]:.4f} (other leaves as green tea); RTD tea beverage {rtd:.3f}; RTD share range x0.5-x1.5')
    notes[89] = 'Brewed and ready-to-drink tea shares from brew.csv'

    # Coffee (90): roasted beans for brewed share + coffee beverage for RTD share.
    b = brew[(brew['编号'] == 90) & (brew['户主年龄'] == 'All')].iloc[0]
    s = float(b['冲泡份额']); beans = 1 / float(b['冲泡得率']); rtd = 1 - s
    lo_rtd, hi_rtd = rtd * .5, min(1, rtd * 1.5)
    C[90] = ('MIX', 'B', [('103211000pJPN', 'kg', s * beans, (1 - lo_rtd) * beans, (1 - hi_rtd) * beans),
                          ('101113000pJPN', 'L', rtd, lo_rtd, hi_rtd)],
             f'coffee: brewed share {s:.3f}, {1/beans:.0f} g liquid per g beans (Part 1 brew.csv); RTD coffee beverage {rtd:.3f}; RTD share range x0.5-x1.5')
    notes[90] = 'Brewed and ready-to-drink coffee shares from brew.csv'

    # Other beverages (91): water + carbonated drink by 2019 energy density.
    e91 = energy_density_2019(t9, 91); cola = e91 / .45
    assert 0 <= cola <= 1
    C[91] = ('MIX', 'C', [('101115000pJPN', 'L', 1 - cola, 1 - cola, 1 - cola), ('101111000pJPN', 'L', cola, cola, cola)],
             f'other beverages: carbonated-drink fraction {cola:.3f} = 2019 group energy {e91:.3f} kcal/g / 0.45 kcal/g; rest bottled water')
    notes[91] = 'cola fraction recomputed from 2019 energy density'
    return C, notes, loss


if __name__ == '__main__':
    C, notes, loss = build_components()
    for fid in (1, 8, 13, 14, 42, 89, 90, 91):
        print(fid, C[fid][2], '|', notes[fid])
