"""Sensitivity of the menu results to the food-group tolerance of Eq. (17).

All eight scales w_g (40, 25, 35, 40, 25, 25, 12.5, 50 g) are multiplied by a factor (0.5 or 2), which scales both the
per-group bound and the summed bound. For every group-pathway cell the one-day model is solved with all conditions
(feasNE) and the seven-day model is solved as a feasibility problem (zero objective) with the basket, N and E applied to
the seven-day mean. Everything else is unchanged from menus_v2.py and menus_week.py.

  python3 tolerance_sensitivity.py 0.5 2      -> ../results_v2_tolerance/tol_<factor>.csv
"""
import os, sys
import numpy as np, pandas as pd
from scipy.optimize import milp, Bounds, LinearConstraint
import menus_v2 as M
import menus_week as MW

OUT = M.OUT / 'tolerance'; OUT.mkdir(exist_ok=True)
W0 = M.W.copy()
CODE = {'optimal': 'Y', 'time_limit': 'Y', 'infeasible': 'N', 'undetermined': '?'}


def week_feas(i, tl):
    d, sc, nx, f, integ, ub, Am, lo, hi = MW.build_week(i, 'basket', None)
    r = milp(np.zeros(len(f)), integrality=integ, bounds=Bounds(np.zeros(len(f)), ub),
             constraints=LinearConstraint(Am, lo, hi), options={'time_limit': tl, 'presolve': True})
    if r.x is None: return 'N' if r.status == 2 else '?'
    return 'Y'


def job(a):
    fac, i, kind = a
    M.W[:] = W0 * fac                      # module-level scales used by both models (Eq. 17)
    c = M.CASE.iloc[i]
    if kind == 'day': s = CODE[M.solve(i, 'basket', None, 'feasNE', tl=180)['status']]
    else: s = week_feas(i, int(os.environ.get('TLW', 600)))
    return dict(factor=fac, row=i, sex=c.sex, age=c.age, scenario=c.scenario, model=kind, status=s)


if __name__ == '__main__':
    from multiprocessing import Pool
    cells = [i for i in range(len(M.CASE)) if M.CASE.scenario[i] != '2019']
    for fac in [float(x) for x in sys.argv[1:]]:
        jobs = [(fac, i, k) for k in ('week', 'day') for i in cells]
        rows = []
        with Pool(int(os.environ.get('NPROC', 1))) as pool:
            for k, r in enumerate(pool.imap_unordered(job, jobs)):
                rows.append(r); print(fac, k, len(jobs), r['row'], r['scenario'], r['model'], r['status'], flush=True)
                pd.DataFrame(rows).to_csv(OUT / f'tol_{fac:g}_partial.csv', index=False, encoding='utf-8-sig')
        pd.DataFrame(rows).sort_values(['model', 'scenario', 'row']).to_csv(OUT / f'tol_{fac:g}.csv', index=False, encoding='utf-8-sig')
    print('DONE')
