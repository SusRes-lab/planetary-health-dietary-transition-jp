"""2019 environmental footprints of the Part 1 baskets and screening against the
five per-person food-sector SOS of Gebara et al. 2025 (Nature Food 6, 466-477).

Chain for every food group i (per g eaten):
  product_i = Σ_c factor_ic                         mapping_2019.py (refuse, yield, brew/RTD)
  × 1/(1 − household edible loss_i)                  Part 1 loss.csv (main)
  × 1/(1 − distribution loss)                        sensitivity only (uniform 5%, illustrative)
  footprint = product × IDEA per-unit flow (CORE/JPN datasets; GLO = background sensitivity)

Indicators (per person per day):
  GHG      IPCC 2021 GWP100 incl. LULUCF                kg CO2-eq    vs SOS GHG
  Land     occupation of arable + paddy + orchard + plantation, m2*yr vs SOS Land (arable-eq)
  Water    blue water consumed: surface + ground consumptive use
           + irrigation transpiration (surface, ground)  m3           vs SOS Water
  P        total P to water (unspecified)               kg P         vs SOS P (conditional)
  EINES    LIME3 biodiversity damage                    species      exploratory, own SOS
"""
from pathlib import Path
from settings import WORK, MATRIX, PUBLIC, idea_root
import json
import numpy as np
import pandas as pd
from mapping_2019 import build_components, P1, energy_density_2019

HERE = WORK
R = HERE / 'results'
LAND = ['land_arable', 'land_rice_paddy', 'land_orchard', 'land_misc_plantation']
BLUE = ['water_surface_consumptive', 'water_ground_consumptive', 'water_transp_surface', 'water_transp_ground']
IND = {'GHG': 'GWP100_LULUCF', 'GHG_noLULUCF': 'GWP100_noLULUCF', 'Land': 'land_crop', 'Water': 'blue_water',
       'P': 'P_water', 'N_water_uncorrected_diagnostic': 'N_water', 'EINES': 'EINES_prod_global'}
SCEN = {'基线': 'Original'}
DIST_LOSS = 0.05
# Exploratory biodiversity SOS in LIME3 units (EINES): Gebara's PB of 10 E/MSY
# applied to an assumed species total, shared with Gebara's own food-sector
# biodiversity shares and 2020 population. Species totals are assumptions.
SPECIES = {'all_eukaryotes_8.7M': 8.7e6, 'vascular_plants_0.39M': 3.9e5}


def flows():
    f = pd.read_csv(HERE / 'private/idea_product_flows_private.csv', index_col=0)
    f['land_crop'] = f[LAND].sum(1)
    f['blue_water'] = f[BLUE].sum(1)
    f['blue_water_consumptive_only'] = f[BLUE[:2]].sum(1)
    # Total P to water: correct for IDEA's ~10x hectare-conversion error in
    # crop direct-P entries (Haruta 2015; JSWE 2012), propagated through the 9153-product
    # supply matrix (Data_and_code/freshwater_recalculation, 01-05). Raw value kept.
    corr = pd.read_csv(MATRIX / 'corrected_product_coefficients_private.csv').set_index('Code')
    assert f.index.isin(corr.index).all() and np.allclose(f.P_water, corr.loc[f.index, 'Original'], rtol=1e-9)
    f['P_water_uncorrected'] = f.P_water
    f['P_water'] = corr.loc[f.index, 'Corrected'].values
    # N to water shows the same ~10x pattern against the manual's formula (e.g. cabbage);
    # no correction is available, so N is reported as an uncorrected diagnostic only.
    return f


def per_gram(C, f, loss, region='JPN'):
    rows = []
    cols = list(IND.values()) + ['blue_water_consumptive_only', 'P_water_uncorrected'] + LAND
    for fid, (m, cls, comps, basis) in C.items():
        hh = 1 / (1 - float(loss.at[fid, '可食损耗率']))
        for case, k in (('central', 2), ('low', 3), ('high', 4)):
            v = {c: 0. for c in cols}; kg = 0.
            for comp in comps:
                code = comp[0].replace('JPN', region)
                assert f.at[code, 'unit'] == comp[1] or (comp[1] == 'kg-小麦粉' and 'kg' in str(f.at[code, 'unit'])), (fid, comp, f.at[code, 'unit'])
                for c in cols: v[c] += comp[k] * f.at[code, c] / 1000   # per g food
                kg += comp[k]
            rows.append(dict(FoodID=fid, Case=case, Region=region, Method=m, Class=cls,
                             Product_per_kg_food=kg, Household_loss=float(loss.at[fid, '可食损耗率']),
                             IDEA_codes=' + '.join(c[0].replace('JPN', region) for c in comps),
                             Conversion_basis=basis, **{c: v[c] * hh for c in cols},
                             **{c + '_no_hh_loss': v[c] for c in ('GWP100_LULUCF', 'land_crop', 'blue_water', 'P_water', 'EINES_prod_global')}))
    return pd.DataFrame(rows)


def baskets():
    b = pd.read_csv(P1 / 'baskets.csv')
    long = b.melt(id_vars=['性别', '年龄', '编号', '食品', '类别', '情景代码分类'], value_vars=list(SCEN), var_name='情景', value_name='g')
    long['Scenario'] = long['情景'].map(SCEN)
    return long.rename(columns={'性别': 'Sex', '年龄': 'Age', '编号': 'FoodID', '食品': 'Food', '类别': 'Category'})


def sos_table():
    s = pd.read_csv(PUBLIC / 'gebara2025_sos_2020.csv')
    out = {}
    for m in ['GHG', 'Land', 'Water', 'P']:
        t = s[s.Metric == m]
        out[m] = dict(central=float(t[t.Row == 'average'].SOS_2020.iloc[0]), low=float(t[t.Row == 'min'].SOS_2020.iloc[0]),
                      high=float(t[t.Row == 'max'].SOS_2020.iloc[0]), options=t[t.Row == 'option'])
    pop = float(s.Population_implied.median())
    bio = s[(s.Metric == 'Biodiversity') & (s.Row == 'option')]
    eines = []
    for name, S in SPECIES.items():
        for r in bio.itertuples():
            eines.append(dict(Species_basis=name, Sharing=r.Sharing, Food_share=r.Food_share,
                              SOS_EINES_per_person_day=10 / 1e6 * S * r.Food_share / pop / 365))
    return out, pd.DataFrame(eines), pop


def main():
    R.mkdir(exist_ok=True)
    C, notes, loss = build_components()
    f = flows()
    pg = pd.concat([per_gram(C, f, loss, 'JPN'), per_gram(C, f, loss, 'GLO')])
    pg['Harmonisation_note'] = pg.FoodID.map(notes)
    pg.to_csv(HERE / 'private/food_group_coefficients_private.csv', index=False)

    b = baskets()
    t9 = pd.read_csv(P1 / 'nhns_food_energy.csv', dtype={'codes': str})
    b['kcal'] = b.g * b.FoodID.map({i: energy_density_2019(t9, i) for i in range(1, 99)})
    keys = ['Sex', 'Age', 'Scenario']
    j = b.merge(pg, on='FoodID')
    vals = list(IND.values()) + ['blue_water_consumptive_only', 'P_water_uncorrected'] + LAND + [c for c in pg.columns if c.endswith('_no_hh_loss')]
    for c in vals: j[c] = j[c] * j.g
    # Food-level contributions (central, JPN) for figures and checks.
    food = j[(j.Case == 'central') & (j.Region == 'JPN')][keys + ['FoodID', 'Food', 'Category', 'g'] + vals]
    food.rename(columns={v: k for k, v in IND.items()}).to_csv(R / 'food_contributions_2019.csv', index=False)

    tot = j.groupby(keys + ['Region', 'Case'], as_index=False)[vals].sum()
    kcal = b.groupby(keys, as_index=False).kcal.sum()
    tot = tot.merge(kcal, on=keys)
    tot = tot.rename(columns={v: k for k, v in IND.items()})
    # Central (JPN), conversion range = min/max across low/high factor cases, background sensitivity = GLO.
    cen = tot[(tot.Region == 'JPN') & (tot.Case == 'central')].drop(columns=['Region', 'Case']).set_index(keys)
    rng = tot[tot.Region == 'JPN'].groupby(keys)[list(IND)].agg(['min', 'max'])
    glo = tot[(tot.Region == 'GLO') & (tot.Case == 'central')].set_index(keys)[list(IND)]
    for k in IND:
        cen[k + '_conv_low'] = rng[(k, 'min')]; cen[k + '_conv_high'] = rng[(k, 'max')]
        cen[k + '_GLO_background'] = glo[k]
        cen[k + '_with_distribution_loss'] = cen[k] / (1 - DIST_LOSS)
    cen['GHG_no_hh_loss'] = cen['GWP100_LULUCF_no_hh_loss']
    cen = cen.reset_index()
    cen.to_csv(R / 'footprints_by_group_2019.csv', index=False)

    # SOS screening.
    S, eines, pop = sos_table()
    rows = []
    for r in cen.itertuples():
        d = r._asdict()
        for m in ['GHG', 'Land', 'Water', 'P']:
            v = d[m]; s = S[m]
            rows.append(dict(Sex=r.Sex, Age=r.Age, Scenario=r.Scenario, Metric=m, Footprint=v,
                             SOS_central=s['central'], SOS_low=s['low'], SOS_high=s['high'],
                             Ratio_central=v / s['central'], Ratio_strict=v / s['low'], Ratio_lenient=v / s['high'],
                             Ratio_envelope_min=d[m + '_conv_low'] / s['high'], Ratio_envelope_max=d[m + '_conv_high'] / s['low'],
                             Ratio_per_2000kcal=v * 2000 / r.kcal / s['central'],
                             Ratio_with_distribution_loss=d[m + '_with_distribution_loss'] / s['central'],
                             Ratio_without_household_loss=(d.get(m + '_no_hh_loss') if m != 'GHG' else d['GHG_no_hh_loss']) / s['central']
                             if m != 'Land' and m != 'Water' and m != 'P' else np.nan))
        for e in eines.itertuples():
            rows.append(dict(Sex=r.Sex, Age=r.Age, Scenario=r.Scenario, Metric=f'Biodiversity_EINES[{e.Species_basis}|{e.Sharing}]',
                             Footprint=r.EINES, SOS_central=e.SOS_EINES_per_person_day, Ratio_central=r.EINES / e.SOS_EINES_per_person_day,
                             Ratio_per_2000kcal=r.EINES * 2000 / r.kcal / e.SOS_EINES_per_person_day))
    sos = pd.DataFrame(rows)
    # Fill no-household-loss ratios for every metric from the stored columns.
    nh = {'GHG': 'GWP100_LULUCF_no_hh_loss', 'Land': 'land_crop_no_hh_loss', 'Water': 'blue_water_no_hh_loss', 'P': 'P_water_no_hh_loss'}
    cidx = cen.set_index(keys)
    for m, c in nh.items():
        sel = sos.Metric == m
        sos.loc[sel, 'Ratio_without_household_loss'] = [cidx.at[(a, b_, c_), c] / S[m]['central'] for a, b_, c_ in sos.loc[sel, keys].itertuples(index=False)]
    sos.to_csv(R / 'sos_screening_by_group_2019.csv', index=False)
    eines.to_csv(R / 'biodiversity_eines_sos_exploratory.csv', index=False)

    # Option-level ratios (each Gebara boundary x sharing principle separately).
    opt = []
    for m in ['GHG', 'Land', 'Water', 'P']:
        for o in S[m]['options'].itertuples():
            t = cen[keys + [m]].copy(); t['Metric'] = m; t['Boundary_basis'] = o.Boundary_basis; t['Sharing'] = o.Sharing
            t['SOS'] = o.SOS_2020; t['Ratio'] = t[m] / o.SOS_2020; t['Source_cell'] = o.Cell
            opt.append(t.drop(columns=[m]))
    pd.concat(opt).to_csv(R / 'sos_ratios_by_boundary_option_2019.csv', index=False)

    summ = sos.groupby(['Metric', 'Scenario'], as_index=False).agg(
        Footprint_mean=('Footprint', 'mean'), Ratio_central_mean=('Ratio_central', 'mean'), Ratio_central_min=('Ratio_central', 'min'),
        Ratio_central_max=('Ratio_central', 'max'), Ratio_strict_mean=('Ratio_strict', 'mean'), Ratio_lenient_mean=('Ratio_lenient', 'mean'),
        Ratio_per_2000kcal_mean=('Ratio_per_2000kcal', 'mean'), Groups_within_central=('Ratio_central', lambda x: int((x <= 1).sum())),
        Ratio_without_hh_loss_mean=('Ratio_without_household_loss', 'mean'), Ratio_with_dist_loss_mean=('Ratio_with_distribution_loss', 'mean'))
    summ.to_csv(R / 'sos_summary_by_scenario_2019.csv', index=False)

    checks = dict(groups=int(cen[['Sex', 'Age']].drop_duplicates().shape[0]), scenarios=int(cen.Scenario.nunique()), rows=len(cen),
                  food_groups=98, idea_products=int(len({c for v in C.values() for c in [x[0] for x in v[2]]})),
                  population_2020_implied=pop, distribution_loss_sensitivity=DIST_LOSS,
                  household_loss_source='Part 1 inputs/loss.csv (MAFF 2014 Table 2-(13))',
                  max_GLO_over_JPN_GHG=float((cen.GHG_GLO_background / cen.GHG).max()),
                  min_GLO_over_JPN_GHG=float((cen.GHG_GLO_background / cen.GHG).min()))
    assert checks['rows'] == 12 and cen[list(IND)].notna().all().all() and (cen[list(IND)] >= 0).all().all()
    (R / 'run_checks.json').write_text(json.dumps(checks, indent=2, ensure_ascii=False))
    pd.set_option('display.width', 220)
    print(json.dumps(checks, indent=1, ensure_ascii=False))
    print(summ[summ.Metric.isin(['GHG', 'Land', 'Water', 'P'])].pivot(index='Scenario', columns='Metric', values='Ratio_central_mean').round(2))
    print(cen.groupby('Scenario')[['GHG', 'Land', 'Water', 'P', 'EINES', 'kcal']].mean())


if __name__ == '__main__':
    main()
