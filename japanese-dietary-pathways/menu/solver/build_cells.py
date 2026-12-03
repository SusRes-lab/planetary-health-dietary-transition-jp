"""Per-cell summaries of the one-day and seven-day menu models (Part 4).

  python3 build_cells.py day    results_v2/all.csv -> feasibility_by_cell.csv, week_todo.csv
  python3 build_cells.py week   + week_summary.csv -> day_week_by_cell.csv

Status codes: Y a menu meeting the conditions was found, N proven infeasible, ? no menu found within the time limit.
Every basket-layer cell is passed to the seven-day model, including cells with no one-day basket match, because the
seven-day mean can average deviations across days.
"""
import os, sys
from pathlib import Path
import pandas as pd

RES = Path(os.environ.get('MENU_OUT', Path(__file__).resolve().parents[1] / 'output' / 'solver'))
CODE = {'optimal': 'Y', 'time_limit': 'Y', 'infeasible': 'N', 'undetermined': '?'}
ORDER = ['Ani-25', 'Ani-50', 'Ani-75', 'Ani-100', 'Flex', 'PSC', 'VGT', 'VGN', 'WSK']


def day():
    d = pd.read_csv(RES / 'all.csv'); d['s'] = d.status.map(CODE)
    P = d.pivot_table(index=['layer', 'row', 'sex', 'age', 'scenario'], columns='objective', values='s', aggfunc='first').reset_index()
    def N(r): return 'Y' if 'Y' in (r.feasN, r.feasNE, r.costmin, r.envmin) else r.feasN
    def NE(r):
        if 'Y' in (r.feasNE, r.costmin): return 'Y'
        if 'N' in (r.feasNE, r.feas, r.feasE) or N(r) == 'N': return 'N'
        return '?'
    P['N'] = P.apply(N, axis=1); P['NE'] = P.apply(NE, axis=1)
    P.to_csv(RES / 'feasibility_by_cell.csv', index=False, encoding='utf-8-sig')
    todo = P[(P.layer == 'basket') & (P.scenario != '2019')][['row', 'layer', 'scenario']]
    todo.to_csv(RES / 'week_todo.csv', index=False)
    x = P[P.layer == 'basket']
    out = [[s, *[int((x[x.scenario == s].feas == v).sum()) for v in 'Y'], *[int((x[x.scenario == s].NE == v).sum()) for v in 'YN?']]
           for s in ORDER]
    print(pd.DataFrame(out, columns=['scen', 'basket_Y', 'NE_Y', 'NE_N', 'NE_?']).to_string(index=False))
    print(len(todo), 'cells for the seven-day model')


def week():
    P = pd.read_csv(RES / 'feasibility_by_cell.csv'); P = P[P.layer == 'basket']
    w = pd.read_csv(RES / 'week_summary.csv'); w['wk'] = w.status.map(CODE); w['wk_status'] = w.status
    cols = ['row', 'wk', 'wk_status', 'NBS', 'NBS2019', 'cost', 'cost2019', 'salt_g', 'GHG_pct', 'Land_pct', 'Water_pct', 'P_pct', 'short', 'distinct_dishes']
    m = P.merge(w[cols], on='row', how='left')
    m.loc[m.scenario == '2019', 'wk'] = 'N'
    assert m.loc[m.scenario != '2019', 'wk'].notna().all(), 'seven-day result missing for some cells'
    m.to_csv(RES / 'day_week_by_cell.csv', index=False, encoding='utf-8-sig')
    out = []
    for s in ORDER:
        y = m[m.scenario == s]; f = lambda c, v: int((y[c] == v).sum())
        out.append([s, f('NE', 'Y'), f('NE', '?'), f('wk', 'Y'), f('wk', 'N'), f('wk', '?'), int(((y.NE == 'Y') & (y.wk != 'Y')).sum())])
    print(pd.DataFrame(out, columns=['scen', 'day_Y', 'day_?', 'week_Y', 'week_N', 'week_?', 'day_only']).to_string(index=False))


if __name__ == '__main__':
    {'day': day, 'week': week}[sys.argv[1]]()
