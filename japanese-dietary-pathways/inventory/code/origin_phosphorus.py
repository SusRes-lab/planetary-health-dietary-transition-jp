"""Recalculate 2019 dietary mineral-P inputs with Japan's import-origin mix.

Uses locally extracted ecoinvent 3.12 unit exchanges, IDEA 3.4 links and
Japan Customs annual statistics. All licensed exchange-level tables stay private.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from scipy.sparse import identity, load_npz
from scipy.sparse.linalg import splu

from settings import WORK, PUBLIC, MATRIX, idea_root, eco_inputs
IDEA_UNIT = idea_root() / 'AIST-IDEA_v3.4_Manual/Manual_part3_unit process dataset_Ver. 3.4_English'
from mapping_2019 import build_components, P1

P_PER_P2O5 = 62 / 142
P2O5_GRADE = {
    'inorganic phosphorus fertiliser, as P2O5': 1.0,
    'NPK (15-15-15) fertiliser': .15,
    'ammonium nitrate phosphate': .22,
    'diammonium phosphate': .46,
    'monoammonium phosphate': .52,
    'single superphosphate': .21,
    'triple superphosphate': .46,
    'phosphate rock, beneficiated': .32,
}
MAIZE = 'maize grain'
SOY = 'soybean'
BARLEY = 'barley grain'
WHEAT = 'wheat grain'
FEED_ACT = '106111000'
GENERIC_FEED = '015111000'
SOY_ACT = '011311000'
WHEAT_ACT = '011211000'
CRUSH_OIL = ['098111000', '098112000']
FOOD_SOY = {18, 19, 20, 21, 22}
# Uses under the fixed 2019 tariff headings, separate from compound feed recipes.
TRADE = {
    'soybean': ('120190010', '120190090'),
    'feed_maize': ('100590010',),
    'feed_barley': ('100390011', '100390091'),
    'sorghum': ('100790010', '100790090'),
    'soybean_meal': ('230400000',),
    'dry_hay': ('121490090',),
    'wheat': ('100119010', '100199016', '100199019', '100199096', '100199099'),
}
COUNTRY_ISO = {
    'United States of America': 'US', 'Brazil': 'BR', 'Canada': 'CA',
    'Argentina': 'AR', 'Australia': 'AU', 'France': 'FR', 'Germany': 'DE',
    'Spain': 'ES', 'India': 'IN', "People's Republic of China": 'CN',
    'Republic of Korea': 'KR', 'Viet Nam': 'VN', 'Thailand': 'TH',
    'Taiwan': 'TW', 'South Africa': 'ZA', 'Paraguay': 'PY',
    'United Kingdom': 'GB', 'Denmark': 'DK', 'Sweden': 'SE',
}


def customs_totals():
    codes = pd.read_csv(PUBLIC/'customs_country_codes.csv', dtype={'code': str})
    code_to_country = codes.set_index('code').country.to_dict()
    trade = pd.read_csv(PUBLIC/'customs_selected_headings_2019.csv', dtype={'Country': str})
    assert set(trade.Year) == {2019}
    assert set(trade['Exp or Imp']) == {2}
    trade.HS = trade.HS.str.strip("'")
    result = []
    for commodity, hs in TRADE.items():
        rows = trade[trade.HS.isin(hs)]
        assert set(rows.Unit2.str.strip()) == {'MT'}
        tonnes = rows.groupby('Country')['Quantity2-Year'].sum()
        tonnes = tonnes[tonnes > 0]
        assert set(tonnes.index) <= code_to_country.keys()
        for code, amount in tonnes.items():
            country = code_to_country[code]
            result.append((commodity, code, country, COUNTRY_ISO.get(country, country), amount))
    values = pd.DataFrame(result, columns=['Commodity', 'Customs_code', 'Country', 'ISO', 'Tonnes'])
    values['Import_share'] = values.Tonnes / values.groupby('Commodity').Tonnes.transform('sum')
    return values


def ecoinvent_factors():
    eco = pd.read_csv(eco_inputs() / 'eco312_crop_exchanges.csv', low_memory=False)
    eco[['Process', 'Product', 'Dataset']] = eco.ACTIVITY.str.split(' | ', n=2, expand=True, regex=False)
    reference = eco[eco.EXCHANGE.eq(eco.REF_EXCHANGE)].set_index('ACTIVITY_ID')
    exchange = eco[eco.IS_INPUT.eq(1) & eco.FLOW.isin(P2O5_GRADE)].copy()
    assert exchange.UNIT.eq('kg').all() and exchange.FORMULA.isna().all()
    assert exchange.FLOW_TYPE.eq('PRODUCT_FLOW').all()
    exchange['kg_P'] = exchange.AMOUNT * exchange.FLOW.map(P2O5_GRADE) * P_PER_P2O5

    processes = reference[reference.Process.str.startswith(
        ('soybean production', 'maize grain production', 'barley grain production',
         'wheat grain production', 'hay production', 'maize silage production')
    )].copy()
    processes = processes[processes.Product.isin({SOY, MAIZE, BARLEY, WHEAT, 'hay', 'maize silage'})]
    assert processes.UNIT.eq('kg').all()
    assert processes.index.is_unique
    fertilizer_input = exchange.groupby('ACTIVITY_ID').kg_P.sum()
    assert processes.index.isin(fertilizer_input.index).all()
    calc = (fertilizer_input.reindex(processes.index) / processes.AMOUNT).to_dict()

    # Linked ecoinvent domestic markets retain the provider UUID. This
    # distinguishes Brazilian first- and second-crop maize from the same state.
    provider_index = pd.read_csv(eco_inputs() / 'eco312_provider_ids.csv').set_index('PROVIDER_ID').PROVIDER_UUID
    region_rate = {}
    source = {}
    for crop, country, activity in [
        (SOY, 'US', 'market group for soybean'), (SOY, 'BR', 'market for soybean'),
        (MAIZE, 'US', 'market group for maize grain'), (MAIZE, 'BR', 'market for maize grain'),
        (MAIZE, 'AU', 'market group for maize grain'), (MAIZE, 'ZA', 'market for maize grain'), (WHEAT, 'AU', 'market group for wheat grain'),
    ]:
        market = eco[eco.Process.eq(activity) & eco.REGION.eq(country) & eco.IS_INPUT.eq(1) & eco.FLOW.eq(crop)]
        assert abs(market.AMOUNT.sum() - 1) < 1e-5
        links = market.PROVIDER_ID.map(provider_index)
        assert links.notna().all()
        # A market group sometimes links to a state market, not to the farm.
        # Filter to this crop before checking state-market uniqueness.
        by_crop = processes[processes.Product.eq(crop)]
        by_state = by_crop[~by_crop.REGION.duplicated(keep=False)]
        values = links.map(calc).fillna(market.PROVIDER_REGION.map(by_state.reset_index().set_index('REGION').ACTIVITY_ID).map(calc))
        assert values.notna().all()
        region_rate[(crop, country)] = np.average(values, weights=market.AMOUNT)
        source[(crop, country)] = 'ecoinvent national market production mix'
    for crop, country, regions in [
        (SOY, 'AR', ['AR']), (SOY, 'CA', ['CA-QC']), (SOY, 'IN', ['IN']),
        (MAIZE, 'AR', ['AR']), (MAIZE, 'CA', ['CA-QC']),
        (BARLEY, 'CA', ['CA-QC']), (BARLEY, 'FR', ['FR']), (BARLEY, 'DE', ['DE']),
        (BARLEY, 'ES', ['ES']), (BARLEY, 'AU', ['AU-NSW','AU-QLD','AU-SA','AU-TAS','AU-VIC','AU-WA']),
        (WHEAT, 'US', ['US']), (WHEAT, 'CA', ['CA without CA-QC']), (WHEAT, 'FR', ['FR']),
        ('hay', 'CA', ['CA-QC']),
    ]:
        selection = processes[processes.Product.eq(crop) & processes.REGION.isin(regions)]
        assert len(regions) == len(selection), (crop, country, selection.REGION.tolist())
        region_rate[(crop, country)] = np.mean(selection.index.map(calc).to_numpy())
        source[(crop, country)] = 'ecoinvent national or representative subnational farm'
    for crop in (SOY, MAIZE, BARLEY, WHEAT, 'hay', 'maize silage'):
        selection = processes[processes.Product.eq(crop) & processes.REGION.eq('RoW') & processes.Process.eq(crop + ' production')]
        assert len(selection) == 1, (crop, selection.Process.tolist())
        region_rate[(crop, 'RoW')] = calc[selection.index[0]]
        source[(crop, 'RoW')] = 'ecoinvent rest-of-world farm proxy'

    crushing = eco[
        eco.Process.eq('soybean meal and crude oil production') &
        eco.IS_INPUT.eq(1) & eco.FLOW.eq('soybean')
    ].set_index(['Product', 'REGION']).AMOUNT
    assert crushing.index.is_unique
    return region_rate, source, crushing


def add_factors(trade, rates, sources, crush, domestic_soy):
    commodity_crop = {
        'soybean': SOY, 'soybean_meal': SOY, 'feed_maize': MAIZE,
        'feed_barley': BARLEY, 'sorghum': MAIZE, 'dry_hay': 'hay', 'wheat': WHEAT,
    }
    trade = trade.copy()
    trade['Crop_proxy'] = trade.Commodity.map(commodity_crop)
    trade['Dataset_origin'] = [
        iso if (crop, iso) in rates else 'RoW'
        for crop, iso in zip(trade.Crop_proxy, trade.ISO)
    ]
    keys = list(zip(trade.Crop_proxy, trade.Dataset_origin))
    trade['P_kg_per_kg_raw_crop'] = [rates[k] for k in keys]
    trade['Crop_source'] = [sources[k] for k in keys]
    trade['Crop_equivalent_per_kg'] = [
        crush.get(('soybean meal', iso), crush['soybean meal', 'RoW'])
        if commodity == 'soybean_meal' else 1.0
        for commodity, iso in zip(trade.Commodity, trade.ISO)
    ]
    trade['P_kg_per_kg_import'] = trade.P_kg_per_kg_raw_crop * trade.Crop_equivalent_per_kg
    weighted = (trade.P_kg_per_kg_import * trade.Import_share).groupby(trade.Commodity).sum().to_dict()
    import_soy = weighted['soybean']
    total_import = trade.loc[trade.Commodity.eq('soybean'), 'Tonnes'].sum()
    total_meal_import = trade.loc[trade.Commodity.eq('soybean_meal'), 'Tonnes'].sum()

    # MAFF FY2019 food-grade split and domestic production, plus the fixed
    # calendar-year oil-pressing survey (sheet 2019, AE78 and AE85).
    oil_table = pd.read_csv(PUBLIC/'maff_oil_2019_annual_totals.csv').set_index('sheet_row').sum_tonnes
    domestic_crushed_meal = oil_table.loc[78] + oil_table.loc[85]
    crushed_domestic_bean_share = oil_table.loc[6] / (oil_table.loc[6] + oil_table.loc[13])
    crush_soy = crushed_domestic_bean_share * domestic_soy + (1 - crushed_domestic_bean_share) * import_soy
    meal_yield = oil_table.loc[85] / oil_table.loc[13]
    oil_yield = oil_table.loc[49] / oil_table.loc[13]
    food_dom = 210 / 1019
    whole_dom = 217000 / (217000 + total_import)
    meal_dom = domestic_crushed_meal / (domestic_crushed_meal + total_meal_import)
    meal_equivalent = crush['soybean meal', 'RoW']
    oil_score = crush['soybean oil, crude', 'RoW'] * oil_yield
    joint_score = meal_equivalent * meal_yield + oil_score
    weighted['food_grade_soy'] = food_dom * domestic_soy + (1 - food_dom) * import_soy
    weighted['food_grade_soy_US_only'] = food_dom * domestic_soy + (1 - food_dom) * rates[(SOY, 'US')]
    weighted['all_market_soy'] = whole_dom * domestic_soy + (1 - whole_dom) * import_soy
    weighted['crush_soy'] = crush_soy
    weighted['meal_import_only'] = weighted['soybean_meal']
    weighted['soybean_meal'] = (
        meal_dom * crush_soy * meal_equivalent / joint_score +
        (1 - meal_dom) * weighted['meal_import_only']
    )
    weighted['meal_mass_allocation'] = (
        meal_dom * crush_soy +
        (1 - meal_dom) * (trade.loc[trade.Commodity.eq('soybean_meal'), 'P_kg_per_kg_raw_crop'] *
                         trade.loc[trade.Commodity.eq('soybean_meal'), 'Import_share']).sum()
    ) / (meal_yield + oil_yield)
    weighted['meal_unresolved_crushers_low'] = weighted['soybean_meal'] - (
        (1 - meal_dom) * (
            trade.loc[trade.Commodity.eq('soybean_meal') & trade.Dataset_origin.eq('RoW'), 'Import_share'].sum()
        ) * (rates[(SOY, 'RoW')] - rates[(SOY, 'US')]) * crush['soybean meal', 'RoW']
    )
    weighted['domestic_meal_share'] = meal_dom
    weighted['oil_economic_share'] = oil_score / joint_score
    weighted['oil_mass_share'] = oil_yield / (oil_yield + meal_yield)
    return trade, weighted


def read_idea_feed_links(codes, graph):
    records = []
    for parent in codes:
        v = graph.get(parent, {})
        if not any(x[3][:9] in {GENERIC_FEED, '098100640'} and x[6] == 'kg' and x[5] > 0
                   for x in v.get('inputs', [])):
            continue
        file = IDEA_UNIT / f'P{parent}.xlsx'
        if not file.exists():
            continue
        w = load_workbook(file, read_only=True, data_only=True)
        reference = next((r[5] for r in v['products'] if r[3] == parent), 1)
        for row in w.worksheets[2].values:
            x = [z for z in row if z is not None]
            if len(x) < 7 or x[2] != 'input' or x[6] != 'kg' or not isinstance(x[5], (int, float)) or x[5] <= 0:
                continue
            if x[3][:9] not in {GENERIC_FEED, '098100640'}:
                continue
            tag = re.search(r'Original name:\s*(.*?)\s*/', ' '.join(map(str, x[7:])))
            original = tag[1].strip().lower() if tag else ''
            if x[3][:9] == '098100640' and original != 'soybean oil residue':
                continue
            if x[3][:9] == '098100640':
                kind = 'soybean_meal'
            elif original == 'corn':
                kind = 'feed_maize'
            elif original == 'naked barley':
                kind = 'feed_barley'
            elif original == 'sorghum':
                kind = 'sorghum'
            elif original == 'forage crop':
                kind = 'forage_crop'
            else:
                kind = 'unassigned'
            records.append((parent, x[3], original, kind, float(x[5]) / reference))
        w.close()
    return pd.DataFrame(records, columns=['Parent', 'Input', 'Original_name', 'Kind', 'kg_per_ref'])


def exposure_matrices(index):
    components, _, loss = build_components()
    labels=pd.Index(range(1,99),name='FoodID')
    demand=np.zeros((len(index),98));soy=np.zeros_like(demand)
    for fid in labels:
        for code,unit,central,low,high in components[fid][2]:
            demand[index[code],fid-1]+=central/(1000*(1-loss.at[fid,'可食损耗率']))
        if fid in FOOD_SOY:soy[:,fid-1]=demand[:,fid-1]
    return labels,demand,soy


def add_feed(direct, index, links, factors, types, use_maff_recipe=False):
    selected = links[links.Kind.isin(types)].copy()
    if use_maff_recipe:
        shares = {'feed_maize': 1177/2416, 'sorghum': 42/2416, 'soybean_meal': 302/2416}
        for kind, weight in shares.items():
            match = selected.Kind.eq(kind) & selected.Parent.str.startswith(FEED_ACT)
            if match.any():
                assert selected[match].groupby('Parent').size().eq(1).all()
                selected.loc[match, 'kg_per_ref'] = weight
    selected['kg_P_per_parent'] = selected.kg_per_ref * selected.Kind.map(factors)
    assert selected.kg_P_per_parent.notna().all()
    for parent, value in selected.groupby('Parent').kg_P_per_parent.sum().items():
        direct[index[parent]] += value
    return direct


def solve():
    trade = customs_totals()
    rates, sources, crush = ecoinvent_factors()
    codes = json.loads((MATRIX / 'matrix_codes_private.json').read_text())
    index = {c: i for i, c in enumerate(codes)}
    A = load_npz(MATRIX / 'upstream_matrix_private.npz').tocsc()
    graph = json.loads((MATRIX / 'unit_graph_private.json').read_text())
    solve = splu(identity(len(codes), format='csc') - A)
    labels, all_demand, soy_food_demand = exposure_matrices(index)

    selector = np.zeros(len(codes))
    p_codes = [index['161100201m'+r] for r in ('JPN','GLO')]
    selector[p_codes] = P_PER_P2O5
    direct = np.asarray(A @ selector)
    # The fertilizer-commodity rows carry their own reference flow in the old trace.
    # Retain that bookkeeping to reproduce the old result.
    assert np.allclose(direct[p_codes], 0)
    base_factors = solve.solve(selector)
    assert np.allclose(base_factors, solve.solve(direct) + selector, atol=1e-10)
    base = 1000 * all_demand.T @ base_factors
    original=pd.read_csv(WORK/'private/eat_springmann_coefficients_private.csv').set_index('FoodID')
    assert np.allclose(base,original.loc[labels,'P_fert']*1000)
    soy_idx = [index[SOY_ACT+'p'+r] for r in ('JPN','GLO')]
    idea_soy = float(direct[soy_idx[0]])
    assert np.allclose(direct[soy_idx], idea_soy)
    trade, factors = add_factors(trade, rates, sources, crush, idea_soy)
    links=read_idea_feed_links(codes,graph)
    added = {'feed_maize', 'feed_barley', 'sorghum', 'soybean_meal'}
    assert set(links.Kind) >= added | {'forage_crop'}
    assert not links.loc[links.Kind.eq('soybean_meal'), 'Input'].isin(index).any()

    # Fresh forage sensitivity uses ecoinvent RoW fresh maize silage for the domestic
    # component and origin-weighted imported dry hay, adjusted to the same dry-matter
    # basis. The 77% roughage self-sufficiency is a TDN share and approximates the
    # as-fed mix for this sensitivity only.
    factors['forage_crop'] = .77*rates[('maize silage','RoW')] + .23*factors['dry_hay']*(.35/.85)
    factors['unassigned'] = factors['forage_crop']

    # Split the existing soybean oil and meal burden as a pair. Soybean-oil
    # processing was originally charged virtually all primary soybean inputs.
    # Use the physical yields from the fixed MAFF calendar-2019 pressing survey.
    # Rebase ecoinvent post-allocation coefficients to the physical MAFF yields,
    # so the joint oil and meal allocation adds to one for Japanese crushers.
    oil_economic_share = factors['oil_economic_share']
    oil_mass_share = factors['oil_mass_share']

    def direct_soy(delta, intensity):
        delta[soy_idx] += intensity - direct[soy_idx]

    def add_oil_coproduct(delta, allocated_share, intensity):
        for root in CRUSH_OIL:
            for region in ('JPN','GLO'):
                i = index[root + 'p' + region]
                kg_soy = float(A[i, soy_idx].sum())
                delta[i] += kg_soy * (allocated_share - 1) * intensity

    def results(name, delta, food_soy=None):
        change = solve.solve(delta)
        adjusted = base + 1000 * (all_demand.T @ change)
        if food_soy is not None:
            adjustment = np.zeros(len(codes))
            adjustment[soy_idx] = food_soy - factors['all_market_soy']
            adjusted += 1000 * (soy_food_demand.T @ solve.solve(adjustment))
        return pd.Series(adjusted, index=labels, name=name)

    rows = [pd.Series(base, index=labels, name='IDEA_original_trace')]
    soy_delta = np.zeros(len(codes))
    direct_soy(soy_delta, factors['all_market_soy'])
    food_soy = factors['food_grade_soy']
    rows.append(results('soy_origins_only', soy_delta, food_soy))

    # Extra adjustment for crushing beans that are nearly all imported, plus a
    # paired soy-oil allocation in the existing IDEA oil/processed-food paths.
    def oil_delta(delta, share):
        add_oil_coproduct(delta, share, factors['crush_soy'])
        for root in CRUSH_OIL:
            for region in ('JPN','GLO'):
                i = index[root + 'p' + region]
                delta[i] += float(A[i, soy_idx].sum()) * (factors['crush_soy'] - factors['all_market_soy'])

    named = add_feed(soy_delta.copy(), index, links, factors, added)
    oil_delta(named, oil_economic_share)
    rows.append(results('identified_feed', named, food_soy))
    central = add_feed(named.copy(), index, links, factors, {'forage_crop'})
    rows.append(results('identified_feed_plus_forage_proxy', central, food_soy))
    rows.append(results('also_impute_unspecified_feed', add_feed(central.copy(), index, links, factors, {'unassigned'}), food_soy))
    observed = add_feed(soy_delta.copy(), index, links, factors, added | {'forage_crop'}, use_maff_recipe=True)
    oil_delta(observed, oil_economic_share)
    rows.append(results('MAFF_recipe_plus_forage_proxy', observed, food_soy))
    mass_factors = dict(factors, soybean_meal=factors['meal_mass_allocation'])
    mass = add_feed(soy_delta.copy(), index, links, mass_factors, added | {'forage_crop'})
    oil_delta(mass, oil_mass_share)
    rows.append(results('mass_allocation_plus_forage_proxy', mass, food_soy))
    cutoff = add_feed(soy_delta.copy(), index, links, factors, added - {'soybean_meal'})
    oil_delta(cutoff, 1)
    rows.append(results('cutoff_all_crush_soy_to_oil_no_forage', cutoff, food_soy))
    lower_meal = dict(factors, soybean_meal=factors['meal_unresolved_crushers_low'])
    lower = add_feed(soy_delta.copy(), index, links, lower_meal, added)
    oil_delta(lower, oil_economic_share)
    rows.append(results('unresolved_meal_origins_US_proxy_no_forage', lower, food_soy))
    rows.append(results('unresolved_meal_and_all_food_import_soy_US_no_forage', lower, factors['food_grade_soy_US_only']))

    # Optional stress check on the next major import: food wheat. Retain its
    # IDEA domestic share and replace fertilizer at the wheat farm only.
    wt = trade.loc[trade.Commodity.eq('wheat'), 'Tonnes'].sum()
    domestic_share = 1037000 / (1037000 + wt)
    wheat_delta = np.zeros(len(codes))
    for region in ('JPN','GLO'):
        i = index[WHEAT_ACT+'p'+region]
        wheat_delta[i] = (1 - domestic_share) * (factors['wheat'] - direct[i])
    rows.append(results('also_origin_adjust_food_wheat', central + wheat_delta, food_soy))
    rows.append(results('combined_lower_inputs', lower + wheat_delta, factors['food_grade_soy_US_only']))

    out=pd.concat(rows,axis=1)
    out.to_csv(WORK/'private/importP_g_per_g.csv')
if __name__=='__main__':solve()
