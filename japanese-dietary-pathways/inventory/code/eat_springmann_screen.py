"""Screen the 2019 baskets with the indicator definitions of EAT-Lancet 2019
(Willett et al., Table 3) and Springmann et al. 2018 (Nature 562, 519-525),
so that results are comparable with studies that use those boundaries
(e.g. Moberg et al. 2020 for Sweden).

New indicators (per person per day):
  N_fert   mineral fertilizer N applied, kg N. IDEA crop processes take the
           intermediate product 'fertilizer, content of nitrogen' (161100200m,
           kg-N). Cumulative demand for it is traced through the 9,153-product
           IDEA technology matrix (Data_and_code/freshwater_recalculation/
           upstream_matrix_private.npz), so feed crops for livestock are included.
  P_fert   mineral fertilizer P applied, kg P = cumulative demand for
           'fertilizer, content of phosphoric acid' (161100201m, kg-P2O5) x 62/142.
  GHG_nonCO2_agri  agricultural CH4 and N2O only (enteric/manure, rice, soils,
           manure N2O, agricultural burning), AR6 GWP100 (CH4 27.0, N2O 273), kg CO2-eq.
           This is the scope of the EAT-Lancet and Springmann climate boundaries.
Unchanged: cropland (arable+paddy+orchard+plantation) and blue water.
IDEA's 'feed and forage crop' process carries no mineral-fertilizer input, so
the traced N_fert/P_fert miss most feed-chain fertilizer (a lower bound).
*_feed_imputed adds, per kg of feed crop demanded, the fertilizer of IDEA corn
per m2 of cropland times the feed crop's cropland per kg.
Manure N/P applied to fields is not an IDEA intermediate flow and is NOT
included, so N_fert and P_fert are lower bounds of total application.

Boundaries are global annual values; per person per day uses the 2020
population implied by Gebara et al. (7.795e9) to stay consistent with the main
screen, with a 2050 sensitivity (9.735e9, UN WPP 2019 medium) because both
sources set their boundaries for 2050.
"""
from pathlib import Path
from settings import WORK, MATRIX, PUBLIC, idea_root
import json
import numpy as np
import pandas as pd
from scipy.sparse import load_npz, identity
from scipy.sparse.linalg import splu
from mapping_2019 import build_components, P1

HERE = WORK
R = HERE / 'results'
FW = MATRIX
POP = {'2020': 7.794798739e9, '2050': 9.735e9}
P_PER_P2O5 = 62 / 142
# (central, low, high) global annual values
B = {
    'EAT-Lancet 2019': {'GHG_nonCO2_agri': (5.0e12, 4.7e12, 5.4e12), 'N_fert': (90e9, 65e9, 130e9), 'P_fert': (8e9, 6e9, 16e9),
                        'Land': (13e12, 11e12, 15e12), 'Water': (2500e9, 1000e9, 4000e9)},
    'Springmann 2018': {'GHG_nonCO2_agri': (4.7e12, 4.3e12, 5.3e12), 'N_fert': (69e9, 52e9, 113e9), 'P_fert': (16e9, 8e9, 17e9),
                        'Land': (12.6e12, 10.6e12, 14.6e12), 'Water': (1980e9, 780e9, 3190e9)},
}
UNIT = {'GHG_nonCO2_agri': 'kg CO2-eq', 'N_fert': 'kg N', 'P_fert': 'kg P', 'N_fert_feed_imputed': 'kg N', 'P_fert_feed_imputed': 'kg P',
        'Land': 'm2 cropland*yr', 'Water': 'm3 blue water'}
BASE = {'N_fert_feed_imputed': 'N_fert', 'P_fert_feed_imputed': 'P_fert'}
SC = {'基线': 'Original'}


def cumulative_fertilizer(codes_needed):
    A = load_npz(FW / 'upstream_matrix_private.npz').tocsr()   # A[i, j] = input of j per unit of i
    codes = json.loads((FW / 'matrix_codes_private.json').read_text())
    ix = {c: i for i, c in enumerate(codes)}
    n = len(codes)
    lu = splu((identity(n, format='csc') - A).T.tocsc())
    fert = {'N': ['161100200mJPN', '161100200mGLO'], 'P2O5': ['161100201mJPN', '161100201mGLO']}
    # IDEA 'feed and forage crop' (015111000p) has no mineral-fertilizer inputs, so feed-chain
    # fertilizer is missing from the trace. Imputation: give each kg of feed crop the cumulative
    # fertilizer per m2 of IDEA corn (JPN), the main compound-feed grain, applied to the
    # cropland occupied per kg of feed crop (fresh weight; IDEA LCI land flows).
    feed = ['015111000pJPN', '015111000pGLO']
    corn = cumulative_single(lu, ix, n, '011411000pJPN', fert)
    fl = pd.read_csv(HERE / 'private/idea_product_flows_private.csv', index_col=0)
    lc = lambda c: fl.loc[c, ['land_arable', 'land_rice_paddy', 'land_orchard', 'land_misc_plantation']].sum()
    area_ratio = lc('015111000pJPN') / lc('011411000pJPN')       # m2 per kg feed crop / m2 per kg corn
    corn = {k: v * area_ratio for k, v in corn.items()}
    out = {}
    for c in codes_needed:
        e = np.zeros(n); e[ix[c]] = 1
        d = lu.solve(e)                                      # total requirements row of product c
        kf = sum(d[ix[k]] for k in feed)
        out[c] = dict(N=sum(d[ix[k]] for k in fert['N']), P2O5=sum(d[ix[k]] for k in fert['P2O5']), feed_crop_kg=kf,
                      N_imputed=sum(d[ix[k]] for k in fert['N']) + kf * corn['N'], P2O5_imputed=sum(d[ix[k]] for k in fert['P2O5']) + kf * corn['P2O5'])
    # Check: cumulative >= direct for brown rice (direct N 0.0129 kg-N/kg per unit-process file).
    br = cumulative_single(lu, ix, n, '011111000pJPN', fert)
    assert br['N'] >= 0.0129 * 0.999, br
    return pd.DataFrame(out).T, br


def cumulative_single(lu, ix, n, code, fert):
    e = np.zeros(n); e[ix[code]] = 1; d = lu.solve(e)
    return dict(N=sum(d[ix[k]] for k in fert['N']), P2O5=sum(d[ix[k]] for k in fert['P2O5']))


def main():
    C, notes, loss = build_components()
    f = pd.read_csv(HERE / 'private/idea_product_flows_private.csv', index_col=0)
    agri_ch4 = ['CH4_enteric_manure', 'CH4_rice']
    agri_n2o = ['N2O_manure', 'N2O_fertilizer_residues', 'N2O_mineralization', 'N2O_agri_burning']
    f['GHG_nonCO2_agri'] = 27.0 * f[agri_ch4].sum(1) + 273 * f[agri_n2o].sum(1)
    f['Land'] = f[['land_arable', 'land_rice_paddy', 'land_orchard', 'land_misc_plantation']].sum(1)
    f['Water'] = f[['water_surface_consumptive', 'water_ground_consumptive', 'water_transp_surface', 'water_transp_ground']].sum(1)
    needed = sorted({c[0] for v in C.values() for c in v[2]})
    fert, br = cumulative_fertilizer(needed)
    f['N_fert'] = fert.N.reindex(f.index)
    f['P_fert'] = fert.P2O5.reindex(f.index) * P_PER_P2O5
    f['N_fert_feed_imputed'] = fert.N_imputed.reindex(f.index)
    f['P_fert_feed_imputed'] = fert.P2O5_imputed.reindex(f.index) * P_PER_P2O5
    ind = list(UNIT)
    rows = []
    for fid, (m, cls, comps, basis) in C.items():
        hh = 1 / (1 - float(loss.at[fid, '可食损耗率']))
        v = {k: sum(c[2] * f.at[c[0], k] for c in comps) / 1000 * hh for k in ind}
        rows.append(dict(FoodID=fid, **v))
    coef = pd.DataFrame(rows)
    coef.to_csv(HERE / 'private/eat_springmann_coefficients_private.csv', index=False)

    b = pd.read_csv(P1 / 'baskets.csv').melt(id_vars=['性别', '年龄', '编号', '食品'], value_vars=list(SC), var_name='s', value_name='g')
    b['Scenario'] = b.s.map(SC)
    j = b.merge(coef, left_on='编号', right_on='FoodID')
    for k in ind: j[k] = j[k] * j.g
    keys = ['性别', '年龄', 'Scenario']
    tot = j.groupby(keys, as_index=False)[ind].sum().rename(columns={'性别': 'Sex', '年龄': 'Age'})
    food = j[j.Scenario == 'Original'].groupby(['编号', '食品'])[ind].mean()
    (food / food.sum()).round(4).to_csv(R / 'eat_springmann_baseline_food_shares.csv')

    out = []
    for src, bb in B.items():
        for pop_name, pop in POP.items():
            for k in ind:
                c, lo, hi = (x / pop / 365 for x in bb[BASE.get(k, k)])
                t = tot[['Sex', 'Age', 'Scenario', k]].rename(columns={k: 'Footprint'})
                t['Indicator'] = k; t['Unit'] = UNIT[k]; t['Source'] = src; t['Population_basis'] = pop_name
                t['Boundary_central'] = c; t['Boundary_low'] = lo; t['Boundary_high'] = hi
                t['Ratio_central'] = t.Footprint / c; t['Ratio_strict'] = t.Footprint / lo; t['Ratio_lenient'] = t.Footprint / hi
                out.append(t)
    out = pd.concat(out)
    out.to_csv(R / 'eat_springmann_screening_by_group.csv', index=False)
    summ = out.groupby(['Source', 'Population_basis', 'Indicator', 'Scenario'], as_index=False).agg(
        Footprint=('Footprint', 'mean'), Boundary=('Boundary_central', 'first'), Ratio_central=('Ratio_central', 'mean'),
        Ratio_min_group=('Ratio_central', 'min'), Ratio_max_group=('Ratio_central', 'max'),
        Ratio_strict=('Ratio_strict', 'mean'), Ratio_lenient=('Ratio_lenient', 'mean'),
        Groups_exceeding_central=('Ratio_central', lambda x: int((x > 1).sum())))
    summ.to_csv(R / 'eat_springmann_screening_summary.csv', index=False)
    checks = dict(matrix=str(FW / 'upstream_matrix_private.npz'), products=len(needed),
                  brown_rice_cumulative_N_kg_per_kg=br['N'], brown_rice_cumulative_P2O5_kg_per_kg=br['P2O5'],
                  fertilizer_scope='mineral fertilizer N and P2O5 content inputs to IDEA processes; manure excluded',
                  nonCO2_GWP='AR6 GWP100: CH4 27.0, N2O 273; agricultural sources only', populations=POP)
    (R / 'eat_springmann_checks.json').write_text(json.dumps(checks, indent=2, ensure_ascii=False))
    pd.set_option('display.width', 250)
    s = summ[(summ.Population_basis == '2020') & summ.Scenario.isin(['Original', 'WASHOKU', 'VGN', 'Ani-100'])]
    print(s.pivot_table(index=['Source', 'Scenario'], columns='Indicator', values='Ratio_central').round(2))
    print(summ[(summ.Population_basis == '2020') & (summ.Scenario == 'Original')][['Source', 'Indicator', 'Footprint', 'Boundary', 'Ratio_central', 'Ratio_min_group', 'Ratio_max_group', 'Ratio_strict', 'Ratio_lenient']].to_string(index=False))
    print(json.dumps(checks, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
