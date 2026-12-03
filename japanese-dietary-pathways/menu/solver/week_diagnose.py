"""Which conditions rule out a seven-day menu? For every basket cell without a seven-day menu, solve the seven-day
model with the food-group condition alone (B), with B and the nutritional conditions (BN) and with B and the
environmental conditions (BE). Output: results_v2/week_diagnose.csv
"""
import os, sys
import pandas as pd
import menus_v2 as M, menus_week as W


def job(a):
    i, sets = a; c = M.CASE.iloc[i]
    useN, useE = {'B': (False, False), 'BN': (True, False), 'BE': (False, True)}[sets]
    s, _ = W.solve_week(i, 'basket', None, useN, useE, tl=int(os.environ.get('TLW', 300)))
    return dict(row=i, sex=c.sex, age=c.age, scenario=c.scenario, sets=sets, status=s['status'], NBS=s.get('NBS'), NBS2019=s.get('NBS2019'))


if __name__ == '__main__':
    from multiprocessing import Pool
    cell = pd.read_csv(M.OUT / 'day_week_by_cell.csv')
    rows = cell[(cell.layer == 'basket') & (cell.scenario != '2019') & (cell.wk != 'Y')].row.tolist()
    jobs = [(int(i), s) for i in rows for s in ('B', 'BN', 'BE')]
    out = []
    with Pool(int(os.environ.get('NPROC', 1))) as pool:
        for k, r in enumerate(pool.imap_unordered(job, jobs)):
            out.append(r); print(k, len(jobs), r['row'], r['scenario'], r['sets'], r['status'], flush=True)
    pd.DataFrame(out).sort_values(['scenario', 'row', 'sets']).to_csv(M.OUT / 'week_diagnose.csv', index=False, encoding='utf-8-sig')
    print('DONE')
