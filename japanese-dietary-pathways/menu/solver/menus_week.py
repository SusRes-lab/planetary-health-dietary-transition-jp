"""Part 4, seven-day rotation layer.

Every day satisfies the day structure of menus_v2.py (three meals, 1-6 servings per meal, staple in each meal,
main dish at lunch and dinner, at most one soup per meal, meal energy >= 20%, daily energy 95-105% of 2019, dietary
exclusions, daily caps). The pathway basket, the nutrition set N and the environment set E are evaluated on the
seven-day mean, because dietary reference intakes refer to habitual intake. Variety: a main dish (main SV >= 1)
appears at most twice a week and any other dish except rice at most three times.
Objective: minimise the summed standardised deviation of the seven-day mean from the pathway basket (basket layer),
or the summed footprint ratios (pattern layer), so the reported week is the one closest to the pathway.
"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import milp, Bounds, LinearConstraint
import menus_v2 as M

ND, NM, NDAY = M.ND, 3, 7
OUT = M.OUT
TLW = int(os.environ.get('TLW', 600))
MAIN = M.SVM[:, 2] >= 1


def build_week(i, layer, pattern, useN=True, useE=True):
    A, R, GR, IT = M.A, M.R, M.GR, M.IT
    ref = A['ref'][i]; E0 = M.CASE.full_energy[i]; caps = M.caps_for(i, layer, pattern)
    d = np.flatnonzero(caps > 0); nd = len(d); sc = np.where(d == M.RICE, .5, 1.)
    nx = nd * NM * NDAY                                            # index ((k * NDAY) + t) * NM + m
    idx = lambda k, t, m: (k * NDAY + t) * NM + m
    ia = nx; ib = ia + 2 * NDAY; it = ib + 2 * NDAY; ie = it + 22; idev = ie + 1; nv = idev + 8
    rows, lo, hi = [], [], []
    add = lambda v, l=-np.inf, h=np.inf: (rows.append(v), lo.append(l), hi.append(h))
    # pre-compute index arrays for speed
    K = np.arange(nd)
    def selv(coef, t=None, m=None):
        v = np.zeros(nv); ts = range(NDAY) if t is None else [t]; ms = range(NM) if m is None else [m]
        for tt in ts:
            for mm in ms: v[(K * NDAY + tt) * NM + mm] = coef[d] * sc
        return v
    one = np.ones(ND); soup = (IT.role == 4).to_numpy(float)
    for t in range(NDAY):
        for k, j in enumerate(d):
            v = np.zeros(nv); v[[idx(k, t, m) for m in range(NM)]] = sc[k]; add(v, h=caps[j])
        for m in range(NM):
            add(selv(one, t, m), 1, M.MAXD); add(selv(R['center'][:, 0], t, m), .2 * E0)
            add(selv(M.SVM[:, 0], t, m), .5); add(selv(soup, t, m), h=1)
            if m > 0: add(selv(M.SVM[:, 2], t, m), 1)
        add(selv(R['center'][:, 0], t, 2) - selv(R['center'][:, 0], t, 1), 0)
    for k, j in enumerate(d):                                      # weekly variety
        if j == M.RICE: continue
        v = np.zeros(nv); v[[idx(k, t, m) for t in range(NDAY) for m in range(NM)]] = 1; add(v, h=2 if MAIN[j] else 3)
    tg = A['alcohol_target'][i]
    for t in range(NDAY):
        for q in range(2):
            u = GR[:, M.ALC[q]]; a, b = ia + 2 * t + q, ib + 2 * t + q
            v = selv(u, t); v[a] = 1; add(v, tg[q])
            v = selv(u, t); v[a] = 1; v[b] = M.BIGM; add(v, h=tg[q] + M.BIGM)
            v = np.zeros(nv); v[a] = 1; v[b] = -M.BIGM; add(v, h=0)
            v = selv(u, t); v[b] = M.BIGM; add(v, h=tg[q] + M.BIGM)
            v = selv(u, t); v[b] = M.BIGM; add(v, tg[q])
    bgN, alN, bgG = A['bg_nutrients'][i], A['alcohol_nutrients'][i], A['bg_grams'][i]
    def nut(k, t=None):          # daily (t) or seven-day mean (t=None) nutrient k: (vector, constant)
        v = selv(R['center'][:, k], t) / (1 if t is not None else NDAY)
        for tt in (range(NDAY) if t is None else [t]): v[ia + 2 * tt: ia + 2 * tt + 2] = alN[:, k] / (1 if t is not None else NDAY)
        return v, bgN[k]
    def foot(w):
        v = selv(GR @ w) / NDAY
        for tt in range(NDAY): v[ia + 2 * tt: ia + 2 * tt + 2] = w[M.ALC] / NDAY
        return v, bgG @ w
    for t in range(NDAY):
        v, c0 = nut(0, t); add(v, .95 * E0 - c0, 1.05 * E0 - c0)
    v, c0 = nut(0); v = v / ref[0]; v[ie] = -1; add(v, -c0 / ref[0], -c0 / ref[0])
    f = np.zeros(nv)
    if layer == 'basket':
        tgt = M.gmat(A['target_grams'][i]); Gd = M.gmat(GR); gb = M.gmat(bgG)
        for g in range(8):
            v = selv(Gd[:, g]) / NDAY / M.W[g]; c0 = gb[g] / M.W[g]; tw = tgt[g] / M.W[g]
            if tgt[g] == 0: add(v, h=1e-9 - c0); continue
            v1 = v.copy(); v1[idev + g] = -1; add(v1, h=tw - c0)
            v2 = -v; v2[idev + g] = -1; add(v2, h=c0 - tw)
        v = np.zeros(nv); v[idev:idev + 8] = 1; add(v, h=2); f[idev:idev + 8] = 1
    if useN:
        T = A['base_nbs'][i]; nb = A['base_nutrients'][i]
        for k in range(1, 23):
            v, c0 = nut(k); v = v / ref[k]; v[it + k - 1] = -1; add(v, -c0 / ref[k])
            v = np.zeros(nv); v[it + k - 1] = 1; v[ie] = -1; add(v, h=0)
        v = np.zeros(nv); v[it:it + 22] = 1; v[ie] = -22 * T / 100; add(v, 0)
        for k in (23, 24, 25):
            v, c0 = nut(k); v = v / ref[k]; v[ie] -= 1; add(v, h=-c0 / ref[k])
        v, c0 = nut(26); v[ie] -= nb[26] / nb[0] * ref[0]; add(v, h=-c0)
    be = A['base_env'][i] if 'environment' in A else np.full(4, np.nan)
    if useE:
        M.require_environment()
        for col in M.ENV:
            v, c0 = foot(A['environment'][:, col]); v = v / be[col]; add(v, h=1 - c0 / be[col])
            if layer == 'pattern': f += v
    integ = np.zeros(nv, int); integ[:nx] = 1; integ[ib:ib + 2 * NDAY] = 1
    ux = np.zeros(nx)
    for k in range(nd): ux[[idx(k, t, m) for t in range(NDAY) for m in range(NM)]] = 3. if d[k] == M.RICE else 1.
    ub = np.r_[ux, np.tile(tg + 1e-9, NDAY), np.ones(2 * NDAY), np.full(22, 10.), 10., np.ones(8)]   # |dev_g|/w_g <= 1 (Eq. 17)
    return d, sc, nx, f, integ, ub, np.array(rows), np.array(lo), np.array(hi)


def evaluate_week(i, d, sc, x, nx):
    A = M.A; X = x[:nx].reshape(len(d), NDAY, NM).round() * sc[:, None, None]
    days, grams, nuts = [], [], []
    for t in range(NDAY):
        xd = np.zeros(ND); xd[d] = X[:, t, :].sum(1)
        g = xd @ M.GR; add = np.maximum(0, A['alcohol_target'][i] - g[M.ALC])
        n = xd @ M.R['center'] + A['bg_nutrients'][i] + add @ A['alcohol_nutrients'][i]
        g = g + A['bg_grams'][i]; g[M.ALC] += add
        c = g @ A['price'][i] + xd @ M.COR['extra_cost'][i]
        lab = lambda j, q: M.IT.label[j] + (f' {q * 165:.0f} g' if j == M.RICE else '')
        meals = ['; '.join(lab(j, X[k, t, m]) for k, j in enumerate(d) if X[k, t, m] > 1e-6) for m in range(NM)]
        days.append(dict(day=t + 1, breakfast=meals[0], lunch=meals[1], dinner=meals[2], energy=n[0], cost=c))
        grams.append(g); nuts.append(n)
    g = np.mean(grams, 0); n = np.mean(nuts, 0); ref = A['ref'][i]
    ratio = n[1:23] / ref[1:23] * ref[0] / n[0]; env = g @ A['environment'] if 'environment' in A else np.full(4, np.nan); be = A['base_env'][i] if 'environment' in A else np.full(4, np.nan)
    summ = dict(NBS=float(np.minimum(ratio, 1).mean() * 100), NBS2019=float(A['base_nbs'][i]), cost=float(np.mean([x['cost'] for x in days])),
                cost2019=float(A['base_cost'][i]), salt_g=float(n[26] * 2.54 / 1000), short=', '.join(A['nutrients'][1:23][ratio < 1 - 1e-9]),
                distinct_dishes=int((X.sum((1, 2)) > 0).sum()))
    for j, col in enumerate(M.ENV): summ[M.ENVN[j] + '_pct'] = float(100 * (env[col] / be[col] - 1))
    gg, tg = M.gmat(g), M.gmat(A['target_grams'][i])
    for k, gname in enumerate(['grain', 'pulse', 'veg', 'fruit', 'fish', 'meat', 'egg', 'milk']):
        summ[gname + '_g'] = float(gg[k]); summ[gname + '_target_g'] = float(tg[k])
    summ['max_dev'] = float(np.max(np.abs(gg - tg) / M.W)); summ['sum_dev'] = float(np.sum(np.abs(gg - tg) / M.W))
    return summ, days


def solve_week(i, layer, pattern, useN=True, useE=True, tl=None):
    d, sc, nx, f, integ, ub, Am, lo, hi = build_week(i, layer, pattern, useN, useE)
    r = milp(f, integrality=integ, bounds=Bounds(np.zeros(len(f)), ub), constraints=LinearConstraint(Am, lo, hi),
             options={'time_limit': tl or TLW, 'mip_rel_gap': 1e-3, 'presolve': True})
    if r.x is None: return dict(status='infeasible' if r.status == 2 else 'undetermined'), []
    s, days = evaluate_week(i, d, sc, r.x, nx); s['status'] = 'optimal' if r.status == 0 else 'time_limit'
    return s, days


def job(a):
    i, layer, pat = a; c = M.CASE.iloc[i]
    s, days = solve_week(i, layer, pat)
    key = dict(row=i, sex=c.sex, age=c.age, layer=layer, scenario=c.scenario if layer == 'basket' else pat)
    return dict(**key, **s), [dict(**key, **x) for x in days]


if __name__ == '__main__':
    from multiprocessing import Pool
    P = os.environ.get('WEEKOUT', 'week')                            # output prefix
    todo = pd.read_csv(sys.argv[1])                                 # rows: row, layer, scenario
    jobs = [(int(r.row), r.layer, None if r.layer == 'basket' else r.scenario) for r in todo.itertuples()]
    summ, menus = [], []
    with Pool(int(os.environ.get('NPROC', 1))) as pool:
        for k, (s, ds) in enumerate(pool.imap_unordered(job, jobs)):
            summ.append(s); menus += ds; print(k, len(jobs), s['row'], s['scenario'], s['status'], flush=True)
            pd.DataFrame(summ).to_csv(OUT / f'{P}_summary_partial.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(summ).to_csv(OUT / f'{P}_summary.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(menus).to_csv(OUT / f'{P}_menus.csv', index=False, encoding='utf-8-sig')
    print('DONE')
