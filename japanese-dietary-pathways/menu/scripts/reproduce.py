"""Recreate Fig. 4, Supplementary Tables 8–9 and the four numerical menu sheets."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
PATHWAYS = ['Ani-25', 'Ani-50', 'Ani-75', 'Ani-100', 'PSC', 'VGT', 'VGN', 'WSK', 'Flex']
AGES = ['20-29', '30-39', '40-49', '50-59', '60-69', '70+']
SEX = {'女': 'Women', '男': 'Men'}
FOOTPRINTS = ['GHG_pct', 'Land_pct', 'Water_pct', 'P_pct']
GROUPS = [(sex, age) for sex in SEX for age in AGES]
SUCCESS = ['optimal', 'time_limit']

def group_label(sex, age):
    return SEX[sex] + ' ' + age.replace('-', '–').replace('70+', '≥70')

def run_script(name, args, env):
    subprocess.run([sys.executable, str(HERE / name), *args], env=env, check=True)

def table8(cells, records):
    cells = cells.set_index(['sex', 'age', 'scenario']).sort_index()
    rows = []
    for sex, age in GROUPS:
        values = []
        for pathway in PATHWAYS:
            result = cells.loc[(sex, age, pathway)]
            values.append('●' if result.NE == 'Y' else '○' if result.wk == 'Y' else '–')
        rows.append([group_label(sex, age), *values])
    table = pd.DataFrame(rows, columns=['Group', *PATHWAYS])
    counts = (table[PATHWAYS] != '–').sum(axis=0)
    table.loc[len(table)] = ['One-day or seven-day menu (main analysis)', *[f'{n}/12' for n in counts]]
    sensitivity = []
    for fac in ('0.5', '2'):
        source = records / f'tol_{fac}.csv'
        if not source.is_file(): source = records / 'tolerance' / source.name
        archive = pd.read_csv(source)
        assert len(archive) == 216 and not archive.duplicated(['model','row']).any()
        summary = archive.groupby(['model','scenario','status']).size().unstack(fill_value=0)
        summary = summary.reindex(columns=['Y', 'N', '?'], fill_value=0)
        sensitivity.append(summary.reset_index().assign(tolerance_multiplier=float(fac)))
        feasible = summary.xs('week').Y.reindex(PATHWAYS)
        table.loc[len(table)] = [f'Seven-day menu (tolerances ×{fac})', *[f'{n}/12' for n in feasible]]
    return table, pd.concat(sensitivity, ignore_index=True)

def table9(one_day):
    pattern = one_day[(one_day.layer == 'pattern') & (one_day.objective == 'envmin') &
                      one_day.status.isin(SUCCESS)].set_index(['sex', 'age', 'scenario'])
    rows = []
    for sex, age in GROUPS:
        values = []
        reference = np.nan
        for pattern_name in ('ALL','PSC'):
            key = (sex, age, pattern_name)
            if key not in pattern.index:
                values.extend([np.nan, np.nan])
                continue
            result = pattern.loc[key]
            if np.isfinite(reference):
                assert abs(reference - result.NBS2019) < 1e-9
            reference = result.NBS2019
            largest = max(result[FOOTPRINTS])
            if 'Table_S9_largest_change_1dp' in result:
                # Preserve single rounding from the archived optimization result.
                displayed = result.Table_S9_largest_change_1dp
                assert abs(largest - displayed) <= 0.0550001
            else:
                displayed = largest
            values.extend([result.NBS, displayed])
        rows.append([group_label(sex, age), reference, *values])
    cols = ['Group', 'NBS 2019', 'Omnivorous NBS', 'Omnivorous largest footprint change (%)',
            'Pescatarian NBS', 'Pescatarian largest footprint change (%)']
    return pd.DataFrame(rows, columns=cols).round(1)

def workbook_tables(records, cells, one_day):
    week_days = pd.read_csv(records / 'week_menus.csv').query("layer == 'basket'")
    week = pd.read_csv(records / 'week_summary.csv')
    week = week[week.status.isin(SUCCESS)].copy()
    assert len(week) == week_days['row'].nunique() and week_days.groupby('row').size().eq(7).all()
    day_columns = ['sex', 'age', 'pathway', 'day', 'breakfast', 'lunch', 'dinner', 'energy', 'cost']
    week_cols = ['sex','age','pathway','NBS','NBS2019','cost','cost2019',*FOOTPRINTS,'salt_g','distinct_dishes','short']
    def translate(frame):
        return frame.assign(sex=frame.sex.map(SEX)).rename(columns={'scenario': 'pathway'})
    week_days = translate(week_days)[day_columns].round({'energy': 0, 'cost': 0})
    week = translate(week)[week_cols].round(2)
    hit = cells[(cells.NE == 'Y') & cells.scenario.isin(PATHWAYS)].row
    runs = one_day[one_day.status.isin(SUCCESS)]
    day = runs[(runs.layer == 'basket') & runs.row.isin(hit) & runs.objective.isin(['costmin','feasNE'])]
    day = day.assign(priority=day.objective.map({'costmin': 0, 'feasNE': 1})).sort_values('priority').drop_duplicates('row')
    assert len(day) == len(hit)
    pat = runs[(runs.layer == 'pattern') & (runs.objective == 'envmin')]
    day = pd.concat([day, pat])
    day = translate(day).rename(columns={'pathway': 'pathway_or_pattern'})
    day['selection'] = day.objective.map({'costmin':'lowest cost', 'feasNE':'first found', 'envmin':'smallest largest footprint change'})
    day = day[['layer','sex','age','pathway_or_pattern','selection','breakfast','lunch','dinner','NBS','NBS2019',
               *FOOTPRINTS,'salt_g']].round(2)
    bench = pd.read_csv(records / 'week2019_summary.csv')
    bench = translate(bench[bench.status.isin(SUCCESS)])[[c for c in week_cols if c != 'pathway']].round(2)
    return {'Seven-day menus': week_days, 'Seven-day summary': week, 'Single-day menus': day, '2019 benchmark': bench}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=HERE / 'results', help='Published solver results directory')
    parser.add_argument('--out', type=Path, default=HERE / 'output', help='Output directory')
    opts = parser.parse_args()
    records = opts.results.resolve()
    archived = records == (HERE/'results').resolve()
    dest = opts.out.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        for name in ('all.csv','week_summary.csv'):
            shutil.copyfile(records / name, stage / name)
        for layer in ('day','week'):
            run_script('solver/build_cells.py', [layer], dict(env, MENU_OUT=temp))
        ref = pd.read_csv(records / 'day_week_by_cell.csv')
        cells = pd.read_csv(stage / 'day_week_by_cell.csv')
        pd.testing.assert_frame_equal(cells, ref, check_dtype=False, check_exact=False, atol=1e-10, rtol=1e-10)
        run_script('scripts/figure4.py', [], dict(env, MENU_RESULTS=temp, MENU_OUTPUT=str(dest)))
    cells = cells[cells.scenario.isin(PATHWAYS)].copy()
    assert len(cells) == 108 and not cells.duplicated(['sex','age','scenario']).any()
    if archived:
        assert cells.wk.value_counts().to_dict() == {'Y':66, 'N':42}
        assert (cells.NE == '?').sum() == 13
    one_day = pd.read_csv(records / 'all.csv')
    s8, counts = table8(cells, records)
    s8.to_csv(dest / 'Table_S8.csv', index=False)
    counts.to_csv(dest / 'Table_S8_tolerance_counts.csv', index=False)
    tab9 = table9(one_day)
    tab9.to_csv(dest / 'Table_S9.csv', index=False, float_format='%.1f')
    diagnostics = pd.read_csv(records / 'week_diagnose.csv')
    assert len(diagnostics) == 3 * (cells.wk != 'Y').sum()
    if archived:
        assert (diagnostics.query("sets == 'B'").status == 'infeasible').sum() == 33
    diag = diagnostics.pivot(index=['sex','age','scenario'], columns='sets', values='status').reset_index()
    diag['sex'] = diag.sex.map(SEX)
    diag.to_csv(dest / 'Table_S8_week_diagnostics.csv', index=False)
    keys = {'Seven-day menus':['sex','age','pathway','day'], 'Seven-day summary':['sex','age','pathway'],
            'Single-day menus':['layer','sex','age','pathway_or_pattern'], '2019 benchmark':['sex','age']}
    for sheet,frame in workbook_tables(records,cells,one_day).items():
        columns = keys[sheet]
        assert not frame.duplicated(columns).any()
        if archived:
            expected = pd.read_excel(HERE / 'Supplementary_Data_2_menus.xlsx', sheet_name=sheet)
            pd.testing.assert_frame_equal(frame.sort_values(columns).reset_index(drop=True),
                                          expected.sort_values(columns).reset_index(drop=True),
                                          check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-10)
        frame.to_csv(dest / ('Data2_' + sheet.replace(' ','_') + '.csv'), index=False)
    print(f'Wrote Fig. 4 and Tables S8–S9 to {dest}.')
    if archived: print('All four data sheets match Supplementary Data 2.')

if __name__ == '__main__':
    main()
