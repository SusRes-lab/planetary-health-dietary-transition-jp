"""Part 4, version 2: one-day three-meal menus from 406 Japanese recipes with meal structure, nutrition and
environment constraints.

Day structure (all models)
  three meals; 1-6 whole servings per meal; a dish at most once per meal; daily caps (sides, soups, desserts 1;
  rice up to 3 bowls, chosen in half bowls of 82.5 g, at most 1.5 bowls per meal; others 2); each meal has >= 0.5 staple serving (Food Guide SV; half a bowl of rice is 0.73 SV); at most one soup per meal; lunch and dinner each have >= 1 main-dish
  serving; dish energy of each meal >= 20% of the group's 2019 energy; whole-day energy 95-105% of the group's 2019
  energy including fixed background foods and the sake/spirits top-up; dietary exclusions.
Pathway layer
  basket   the eight food groups within the Part 3 pathway's tolerance (|dev_g|/w_g <= 1 for each group, sum <= 2,
           w = 40, 25, 35, 40, 25, 25, 12.5, 50 g; zero targets stay zero)
  pattern  dietary exclusions only (ALL, PSC, VGT, VGN)
Constraint sets
  N  NBS22 >= group's 2019 NBS; total fat, saturated fat, cholesterol <= DI references (energy-adjusted);
     sodium per reference energy <= group's 2019 level
  E  GHG (incl. LULUCF), cropland, blue water and mineral P (P_origin) each <= group's 2019 level
Problems
  feas, feasN, feasE, feasNE   feasibility (zero objective)
  costmin   minimise food cost under N and E
  envmin    minimise the largest of the four footprint ratios (to 2019) under N
"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import milp, Bounds, LinearConstraint

HERE = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get('MENU_OUT', HERE / 'output' / 'solver'))
OUT.mkdir(exist_ok=True, parents=True)
A = dict(np.load(HERE / 'inputs/pathway_inputs.npz'))
CASE = pd.read_csv(HERE / 'inputs/cases.csv')
R = dict(np.load(HERE / 'inputs/recipe_inputs.npz'))
IT = pd.read_csv(HERE / 'inputs/dishes.csv')
SVM = R['servings']
COR = R
GR = R['grams']
if os.environ.get('MENU_FACTORS'):
    factors = pd.read_csv(os.environ['MENU_FACTORS'], float_precision='round_trip').set_index('food_id')
    if sorted(factors.index) != list(range(1, 99)):
        raise ValueError("MENU_FACTORS must contain one row for each food_id from 1 through 98.")
    A['environment'] = factors.loc[range(1, 99), ['GHG', 'Land', 'Water', 'P_origin']].to_numpy()
    A['base_env'] = A['base_grams'] @ A['environment']
    A['target_env'] = A['target_grams'] @ A['environment']
    if not np.isfinite(A['environment']).all():
        raise ValueError("MENU_FACTORS contains missing or non-finite values.")


def require_environment():
    if 'environment' not in A:
        raise ValueError("Set MENU_FACTORS to the locally licensed, 98-food footprint CSV. "
                         "See menu/README.md for the schema and public reproduction commands.")


W = np.array([40, 25, 35, 40, 25, 25, 12.5, 50]); GIX = [(1, 12), (18, 23), (25, 35), (39, 43), (48, 60), (61, 69), (70, 70), (71, 75)]
ENV = [0, 1, 2, 3]; ENVN = ['GHG', 'Land', 'Water', 'P']
RICE = int(IT.index[IT.id == 708013][0])
ALC = [85, 87]; ND = len(IT); NM = 3; BIGM = 2000.
MAXD = int(os.environ.get('MAXD', 6)); TL = int(os.environ.get('TL', 120))


def gmat(g): return np.stack([g[..., a - 1:b].sum(-1) for a, b in GIX], -1)


def caps_for(i, layer, pattern):
    scen = pattern if layer == 'pattern' else CASE.scenario[i]
    caps = np.where(IT.role.isin([3, 4, 5]), 1, 2).astype(float); caps[IT.id == 708013] = 3
    if scen in ['PSC', 'VGT', 'VGN']: caps[~IT[scen.lower()].astype(bool).values] = 0
    if layer == 'basket':
        t = gmat(A['target_grams'][i]); caps[(gmat(GR)[:, t == 0] > 1e-10).any(1)] = 0
    return caps


def build(i, layer, pattern, obj):
    ref = A['ref'][i]; E0 = CASE.full_energy[i]; caps = caps_for(i, layer, pattern)
    d = np.flatnonzero(caps > 0); nd = len(d); nx = nd * NM
    sc = np.where(d == RICE, .5, 1.)                                  # rice is chosen in half bowls (82.5 g)
    ia, ib, it = nx, nx + 2, nx + 4; ie = it + 22; iz = ie + 1; idev = iz + 1; nv = idev + 8
    rows, lo, hi = [], [], []
    add = lambda v, l=-np.inf, h=np.inf: (rows.append(v), lo.append(l), hi.append(h))
    def day(coef): v = np.zeros(nv); v[:nx] = np.repeat(coef[d] * sc, NM); return v
    def meal(m, coef): v = np.zeros(nv); v[m:nx:NM] = coef[d] * sc; return v
    for k, j in enumerate(d):
        v = np.zeros(nv); v[k * NM:(k + 1) * NM] = sc[k]; add(v, h=caps[j])
    for m in range(NM):
        add(meal(m, np.ones(ND)), 1, MAXD)
        add(meal(m, R['center'][:, 0]), .2 * E0)
        add(meal(m, SVM[:, 0]), .5)                                  # staple (>= 0.5 SV) in every meal
        if m > 0: add(meal(m, SVM[:, 2]), 1)                          # main dish at lunch and dinner
        add(meal(m, (IT.role == 4).to_numpy(float)), h=1)               # at most one soup per meal
    v = meal(2, R['center'][:, 0]) - meal(1, R['center'][:, 0]); add(v, 0)   # symmetry: dinner energy >= lunch
    tg = A['alcohol_target'][i]
    for k in range(2):                                                # a_k = max(0, target_k - used_k)
        u = GR[:, ALC[k]]
        v = day(u); v[ia + k] = 1; add(v, tg[k])
        v = day(u); v[ia + k] = 1; v[ib + k] = BIGM; add(v, h=tg[k] + BIGM)
        v = np.zeros(nv); v[ia + k] = 1; v[ib + k] = -BIGM; add(v, h=0)
        v = day(u); v[ib + k] = BIGM; add(v, h=tg[k] + BIGM)
        v = day(u); v[ib + k] = BIGM; add(v, tg[k])
    bgN, alN, bgG = A['bg_nutrients'][i], A['alcohol_nutrients'][i], A['bg_grams'][i]
    def nut(k): v = day(R['center'][:, k]); v[ia:ia + 2] = alN[:, k]; return v, bgN[k]
    def foot(w): v = day(GR @ w); v[ia:ia + 2] = w[ALC]; return v, bgG @ w
    v, c0 = nut(0); add(v, .95 * E0 - c0, 1.05 * E0 - c0)
    v, c0 = nut(0); v = v / ref[0]; v[ie] = -1; add(v, -c0 / ref[0], -c0 / ref[0])        # e = E / Eref
    if layer == 'basket':
        t = gmat(A['target_grams'][i]); Gd = gmat(GR); gb = gmat(bgG)
        for g in range(8):
            v = day(Gd[:, g]) / W[g]; c0 = gb[g] / W[g]; tw = t[g] / W[g]
            if t[g] == 0: add(v, h=1e-9 - c0); continue
            v1 = v.copy(); v1[idev + g] = -1; add(v1, h=tw - c0)
            v2 = -v; v2[idev + g] = -1; add(v2, h=c0 - tw)
        v = np.zeros(nv); v[idev:idev + 8] = 1; add(v, h=2)
    useN = obj in ('feasN', 'feasNE', 'costmin', 'envmin'); useE = obj in ('feasE', 'feasNE', 'costmin')
    if useN:
        T = A['base_nbs'][i]; nb = A['base_nutrients'][i]
        for k in range(1, 23):
            v, c0 = nut(k); v = v / ref[k]; v[it + k - 1] = -1; add(v, -c0 / ref[k])     # t_k <= N_k/ref_k
            v = np.zeros(nv); v[it + k - 1] = 1; v[ie] = -1; add(v, h=0)                 # t_k <= e
        v = np.zeros(nv); v[it:it + 22] = 1; v[ie] = -22 * T / 100; add(v, 0)
        for k in (23, 24, 25):
            v, c0 = nut(k); v = v / ref[k]; v[ie] -= 1; add(v, h=-c0 / ref[k])
        v, c0 = nut(26); v[ie] -= nb[26] / nb[0] * ref[0]; add(v, h=-c0)
    be = A['base_env'][i] if 'environment' in A else None
    if useE or obj == 'envmin': require_environment()
    for j, col in enumerate(ENV):
        if useE or obj == 'envmin':
            v, c0 = foot(A['environment'][:, col]); v = v / be[col]
            if obj == 'envmin': v[iz] = -1; add(v, h=-c0 / be[col])
            else: add(v, h=1 - c0 / be[col])
    f = np.zeros(nv)
    if obj == 'envmin': f[iz] = 1
    if obj == 'costmin': f = foot(A['price'][i])[0] + day(COR['extra_cost'][i])
    integ = np.zeros(nv, int); integ[:nx] = 1; integ[ib:ib + 2] = 1
    ux = np.repeat(np.where(d == RICE, 3., 1.), NM)                 # up to 1.5 bowls of rice per meal
    ub = np.r_[ux, tg + 1e-9, 1, 1, np.full(22, 10.), 10., 10., np.ones(8)]                # |dev_g|/w_g <= 1 (Eq. 17)
    return d, sc, nx, f, integ, ub, np.array(rows), np.array(lo), np.array(hi)


def evaluate(i, d, sc, xv, nx):
    X = xv[:nx].reshape(-1, NM).round() * sc[:, None]; xd = np.zeros(ND); xd[d] = X.sum(1)
    lab = lambda j, q: IT.label[j] + (f' {q * 165:.0f} g' if j == RICE else '')
    meals = [[lab(j, X[k, m]) for k, j in enumerate(d) if X[k, m] > 1e-6] for m in range(NM)]
    g = xd @ GR; add = np.maximum(0, A['alcohol_target'][i] - g[ALC])
    n = xd @ R['center'] + A['bg_nutrients'][i] + add @ A['alcohol_nutrients'][i]
    g = g + A['bg_grams'][i]; g[ALC] += add
    ref = A['ref'][i]; ratio = n[1:23] / ref[1:23] * ref[0] / n[0]; env = g @ A['environment'] if 'environment' in A else np.full(4, np.nan); be = A['base_env'][i] if 'environment' in A else np.full(4, np.nan)
    out = dict(NBS=float(np.minimum(ratio, 1).mean() * 100), NBS2019=float(A['base_nbs'][i]), NBSpath=float(A['target_nbs'][i]),
               energy=float(n[0]), cost=float(g @ A['price'][i] + xd @ COR['extra_cost'][i]), cost2019=float(A['base_cost'][i]),
               costpath=float(A['target_cost'][i]), sodium_ratio=float(n[26] / ref[26] * ref[0] / n[0]),
               salt_g=float(n[26] * 2.54 / 1000), n_dishes=int(xd.sum()),
               short=', '.join(A['nutrients'][1:23][ratio < 1 - 1e-9]),
               breakfast='; '.join(meals[0]), lunch='; '.join(meals[1]), dinner='; '.join(meals[2]))
    for j, col in enumerate(ENV):
        out[ENVN[j] + '_pct'] = float(100 * (env[col] / be[col] - 1)); out[ENVN[j] + '_path_pct'] = float(100 * (A['target_env'][i][col] / be[col] - 1)) if 'environment' in A else np.nan
    for k, gname in enumerate(['grain', 'pulse', 'veg', 'fruit', 'fish', 'meat', 'egg', 'milk']): out[gname + '_g'] = float(gmat(g)[k])
    return out


def solve(i, layer, pattern, obj, tl=None):
    d, sc, nx, f, integ, ub, Am, lo, hi = build(i, layer, pattern, obj)
    tl = tl or (180 if obj.startswith('feas') else TL)
    r = milp(f, integrality=integ, bounds=Bounds(np.zeros(len(f)), ub), constraints=LinearConstraint(Am, lo, hi),
             options={'time_limit': tl, 'mip_rel_gap': 1e-4, 'presolve': True})
    if r.x is None: return dict(status='infeasible' if r.status == 2 else 'undetermined')
    return dict(status='optimal' if r.status == 0 else 'time_limit', **evaluate(i, d, sc, r.x, nx))


def job(a):
    i, layer, pat, o = a; c = CASE.iloc[i]
    return dict(row=i, sex=c.sex, age=c.age, layer=layer, scenario=c.scenario if layer == 'basket' else pat, objective=o, **solve(i, layer, pat, o))


if __name__ == '__main__':
    from multiprocessing import Pool
    objs = sys.argv[2].split(',') if len(sys.argv) > 2 else ['feas', 'feasN', 'feasE', 'feasNE', 'costmin', 'envmin']
    jobs = []
    if sys.argv[1] in ('basket', 'all'): jobs += [(i, 'basket', None, o) for i in range(len(CASE)) for o in objs]
    if sys.argv[1] in ('pattern', 'all'):
        jobs += [(i, 'pattern', p, o) for i in CASE.index[CASE.scenario == '2019'] for p in ['ALL', 'PSC', 'VGT', 'VGN'] for o in objs]
    rows = []
    with Pool(int(os.environ.get('NPROC', 1))) as pool:
        for k, r in enumerate(pool.imap_unordered(job, jobs)):
            rows.append(r); print(k, len(jobs), r['row'], r['scenario'], r['objective'], r['status'], flush=True)
            if k % 50 == 0: pd.DataFrame(rows).to_csv(OUT / f'{sys.argv[1]}_partial.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(rows).sort_values(['layer', 'row', 'scenario', 'objective']).to_csv(OUT / f'{sys.argv[1]}.csv', index=False, encoding='utf-8-sig')
    print('DONE')
