"""Extract per-reference-flow IDEA v3.4 values for the products this study uses.

Source: AIST-IDEA v3.4 English version (licensed). Output stays in private/ and
must not be shared: it contains product-level licensed coefficients.

Columns written (all per 1 unit of the product's reference unit):
  GWP100_LULUCF   IPCC 2021 GWP100 with LULUCF, kg CO2-eq       (LCIA_result_GWP)
  GWP100_noLULUCF IPCC 2021 GWP100 without LULUCF, kg CO2-eq
  land_<type>     land occupation elementary flows, m2*yr        (LCI_data 0081xx)
  water_<flow>    blue-water consumption flows, m3               (LCI_data)
  P_water         P total to water, unspecified, kg P            (LCI_data 004116)
  N_water, N2O_air, NOx_air   kg                        (LCI_data)
  EINES_<variant> LIME3 biodiversity damage, expected number of extinct species
"""
from pathlib import Path
from settings import WORK, MATRIX, PUBLIC, idea_root
import pandas as pd
from openpyxl import load_workbook

HERE = WORK
SRC = idea_root() / 'AIST-IDEA_v3.4_EnglishVersion.xlsx'
LCI = {'008101': 'land_misc_plantation', '008103': 'land_orchard', '008108': 'land_rice_paddy',
       '008109': 'land_arable', '008107': 'land_forest', '008104': 'land_transport',
       '008105': 'land_building', '008110': 'land_mineral', '008111': 'land_dump',
       '001511400': 'water_surface_consumptive', '001515400': 'water_ground_consumptive',
       '002140400': 'water_transp_surface', '002141400': 'water_transp_ground',
       '002142400': 'water_transp_rain', '001511000': 'water_surface_withdrawal',
       '001515000': 'water_ground_withdrawal',
       '004116': 'P_water', '004112': 'N_water', '004113': 'NH4_water',
       '002114': 'N2O_air', '002118': 'NOx_air',
       # CH4 and N2O by source, for an EAT-Lancet/Springmann-style non-CO2 indicator
       '002104504': 'CH4_enteric_manure', '002104505': 'CH4_rice', '002104506': 'CH4_LULUC_organic_soils', '002104507': 'CH4_LULUC_burning',
       '002107501': 'CO2_unspecified', '002107502': 'CO2_biogenic', '002107503': 'CO2_fossil',
       '002104501': 'CH4_unspecified', '002104502': 'CH4_biogenic', '002104503': 'CH4_fossil',
       '002114504': 'N2O_manure', '002114505': 'N2O_fertilizer_residues', '002114507': 'N2O_mineralization',
       '002114508': 'N2O_LULUC_fertilizer', '002114509': 'N2O_LULUC_organic_soils', '002114510': 'N2O_LULUC_mineralization',
       '002114511': 'N2O_LULUC_burning', '002114512': 'N2O_agri_burning'}
AIR = {}  # NH3 is not an elementary-flow column in the English LCI_data sheet


def main():
    from mapping_2019 import build_components
    mapping = build_components()[0]
    need = {component[0].replace('JPN', region) for item in mapping.values()
            for component in item[2] for region in ('JPN', 'GLO')}
    need.update({'015111000pJPN','015111000pGLO'})
    wb = load_workbook(SRC, read_only=True, data_only=True)
    it = wb['LCI_data'].iter_rows(values_only=True)
    h = [next(it) for _ in range(4)]
    col = {}
    for i, (code, name, unit) in enumerate(zip(h[1], h[2], h[3])):
        if code is not None and str(code) in LCI: col[LCI[str(code)]] = i
        if name in AIR and AIR[name] not in col: col[AIR[name]] = i
    assert len(col) == len(LCI) + len(AIR), sorted(set(list(LCI.values()) + list(AIR.values())) - set(col))
    rows = {}
    for r in it:
        if r[0] in need:
            flow = float(r[4]); d = dict(code=r[0], name=r[1], ref_flow=flow, unit=r[5])
            d.update({k: float(r[i] or 0) / flow for k, i in col.items()}); rows[r[0]] = d
    assert set(rows) == need, need - set(rows)
    out = pd.DataFrame(rows.values()).set_index('code')

    it = wb['LCIA_result_GWP'].iter_rows(values_only=True)
    h = [next(it) for _ in range(6)]
    names = [' '.join(str(x[i]) for x in h[:5] if x[i] is not None) for i in range(len(h[0]))]
    gw = {'GWP100_LULUCF': [i for i, n in enumerate(names) if '2021' in n and '100' in n and 'with LULUCF' in n and 'without' not in n],
          'GWP100_noLULUCF': [i for i, n in enumerate(names) if '2021' in n and '100' in n and 'without LULUCF' in n]}
    assert all(len(v) == 1 for v in gw.values()), (gw, names[:20])
    for r in it:
        if r[0] in need:
            for k, v in gw.items(): out.at[r[0], k] = float(r[v[0]]) / float(r[4])

    it = wb['LCIA_result_LIME3'].iter_rows(values_only=True)
    h = [next(it) for _ in range(5)]
    var = {'EINES_cons_global': 8, 'EINES_cons_japan': 12, 'EINES_prod_global': 16, 'EINES_prod_japan': 20}
    assert all(h[4][i] == 'EINES' for i in var.values()), h[4]
    assert h[4][16] == 'EINES'
    for r in it:
        if r[0] in need:
            for k, i in var.items(): out.at[r[0], k] = float(r[i]) / float(r[4])
    wb.close()
    assert out[['GWP100_LULUCF', 'EINES_prod_global']].notna().all().all()
    out.to_csv(HERE / 'private/idea_product_flows_private.csv')
    print(out.shape); print(out[['name', 'unit', 'GWP100_LULUCF', 'land_arable', 'land_rice_paddy', 'water_surface_consumptive', 'water_transp_surface', 'P_water', 'EINES_prod_global']].head(12).to_string())


if __name__ == '__main__':
    main()
