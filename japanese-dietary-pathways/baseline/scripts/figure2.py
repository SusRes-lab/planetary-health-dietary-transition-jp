from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from . import figure_style as S
DATA = Path(__file__).resolve().parents[1] / 'data'
AGES = ['20-29', '30-39', '40-49', '50-59', '60-69', '70+']
AGE3 = dict(zip(AGES, ['Young', 'Young', 'Mid', 'Mid', 'Elderly', 'Elderly']))
SEX = {'女': 'Female', '男': 'Male'}
METS = [('GHG', 'Greenhouse gas emissions', '#E84D50'), ('Land', 'Cropland occupation', '#79B57F'),
        ('Water', 'Blue water consumption', '#4FB9E3'), ('Pfert', 'Mineral P fertilizer', '#F29A3F')]


def render(out):
    tot = pd.read_csv(DATA / 'baseline_footprints.csv')
    shares = pd.read_csv(DATA / 'footprint_shares.csv')
    labels = pd.read_csv(DATA / 'footprint_ratio_labels.csv').set_index(['Gender','Age3'])
    means = pd.read_csv(DATA / 'footprint_mean_shares.csv').set_index('indicator')
    averaged = shares.drop(columns=['Gender','Group']).groupby('indicator').mean()
    np.testing.assert_allclose(averaged,means[averaged.columns],atol=.101)
    np.testing.assert_allclose(averaged[['Meat','Seafood','Eggs','Soy products','Milk and dairy products']].sum(axis=1),
                               means['Body-building total'],atol=.11)
    budgets = pd.read_csv(DATA / 'central_budgets.csv')
    indicators = {'climate':'GHG', 'cropland':'Land', 'water':'Water', 'mineral_p':'Pfert'}
    ref = {indicators[k]: list(g.value) for k,g in budgets.groupby('indicator')}
    ref['GHG'].append(None)
    f = plt.figure(figsize=(15.48 / 2.54, 10.39 / 2.54))
    # a: polar fan, footprint / reference budget (ring = 1)
    S.label(f, .01, .01, 'a', 10); S.title(f, .045, .015, 'Footprints relative to reference budgets', 7.5)
    a = S.ax(f, .02, .06, .46, .70, projection='polar'); a.set_theta_zero_location('N'); a.set_theta_direction(-1)
    # The reference ring marks a footprint-to-budget ratio of 1.
    base, scale = .45, .55; n = 6; gap = .1; width = (np.pi / 2 - gap) / n
    keys = pd.MultiIndex.from_product([['Female', 'Male'], ['Young', 'Mid', 'Elderly']])
    for j, (m, name, col) in enumerate(METS):
        col_m = 'Pfert_primary' if m == 'Pfert' else m
        v = labels[m].reindex(keys)
        from_group_totals = tot.groupby(['Gender','Age3'])[col_m].mean().reindex(keys) / ref[m][0]
        np.testing.assert_allclose(from_group_totals, v, atol=.012)
        for k, (key, val) in enumerate(v.items()):
            th = j * np.pi / 2 + gap / 2 + (k + .5) * width
            a.bar(th, np.sqrt(val) * scale, width=width * .9, bottom=base, color=col, alpha=.95 if k < 3 else .8, edgecolor='white', lw=.4, hatch='/////' if k >= 3 else None)
            rot = 90 - np.degrees(th)
            a.text(th, base + .1, key[1], rotation=(rot if np.sin(th) >= 0 else rot + 180), ha='center', va='center', fontsize=4.6, color='white', fontweight='bold')
            a.text(th, base + np.sqrt(val) * scale + .07, f'{val:.2f}', rotation=(rot if np.sin(th) >= 0 else rot + 180), ha='center', va='center', fontsize=4.3, color='#333333')
        t0, t1 = j * np.pi / 2 + gap / 2, (j + 1) * np.pi / 2 - gap / 2
        if ref[m][1] is not None:   # Springmann reference as dotted arc, in units of the ring reference
            r2 = ref[m][1] / ref[m][0]; tt = np.linspace(t0, t1, 60)
            a.plot(tt, np.full_like(tt, base + np.sqrt(r2) * scale), color='#333333', ls=':', lw=.8)
        S.curved(a, name, j * np.pi / 2 + np.pi / 4, base + scale * 2.38, size=6.6, spacing=.05 if len(name) < 20 else .041, color=col)
    t = np.linspace(0, 2 * np.pi, 400); a.plot(t, np.full_like(t, base + scale), color='#C0392B', ls='--', lw=.8)
    a.plot(t, np.full_like(t, base), color='#555555', lw=.5)
    a.set_ylim(0, base + scale * 2.55); a.axis('off')
    a.text(0, 0, 'Solid: female\nHatched: male\n\nDashed ring:\nreference budget', ha='center', va='center', fontsize=5.3, color='#444444', linespacing=1.1)
    # b-e: food-group contribution (%) to each indicator
    keys2 = [(s, g) for s in ['Female', 'Male'] for g in AGES]; order = [n for n, _, _ in S.FINE]; colors = {n: c for n, _, c in S.FINE}
    agel = ['20-29', '30-39', '40-49', '50-59', '60-69', 'Above 70']
    for j, (m, name, _) in enumerate(METS):
        x0 = .53 + (j % 2) * .245; y0 = .05 + (j // 2) * .385; a = S.ax(f, x0, y0, .2, .22)
        p = shares.loc[shares.indicator.eq(m)].set_index(['Gender','Group']).reindex(keys2)[order]
        np.testing.assert_allclose(p.sum(axis=1),100,atol=.45)
        bot = np.zeros(12)
        for cat in order:
            a.bar(np.r_[np.arange(6), np.arange(6) + 6.6], p[cat], bottom=bot, width=.85, color=colors[cat], lw=0); bot += p[cat].to_numpy()
        a.set_ylim(0, 100); a.set_yticks([0, 50, 100], ['0%', '50%', '100%']); a.set_xticks(np.r_[np.arange(6), np.arange(6) + 6.6], agel * 2, rotation=90, fontsize=5)
        a.set_xlim(-.6, 12.2); S.clean(a, ('left',)); a.tick_params(axis='x', length=0, pad=1); a.tick_params(axis='y', labelsize=5.5)
        a.set_title(name + ('*' if m == 'Pfert' else ''), fontsize=6.6, pad=2); S.label(f, x0 - .035, y0 - .035, 'bcde'[j], 10)
        f.text(x0 + .05, 1 - y0 - .22 - .08, 'Female', fontsize=6, ha='center', va='top'); f.text(x0 + .155, 1 - y0 - .22 - .08, 'Male', fontsize=6, ha='center', va='top')
    # legend: three-colour headers and sub-groups
    lx, ly = .52, .81
    for k, (grp, col) in enumerate([('Body-building', '#C0161C'), ('Energy-giving', '#EC7D2E'), ('Body-regulating', '#1E7A35')]):
        f.patches.append(Rectangle((lx + k * .16, 1 - ly - .03), .155, .03, transform=f.transFigure, fc=col, ec='none'))
        f.text(lx + k * .16 + .0775, 1 - ly - .015, grp, color='white', fontsize=6.5, fontweight='bold', ha='center', va='center')
        names = [nm for nm, _, _ in S.FG[grp]][::-1]
        for i, nm in enumerate(names):
            xx = lx + k * .16 + (i % 2) * .07; yy = ly + .035 + (i // 2) * .028
            S.title(f, xx, yy, '●', 6.5, color=colors[nm]); S.title(f, xx + .011, yy + .001, nm.replace('Milk and dairy products', 'Dairy').replace('Tuber or starchy vegetables', 'Tubers').replace('Soy products', 'Soy'), 5.6)
    for i, nm in enumerate(['Seasonings', 'Snacks', 'Beverages', 'Alcohol', 'Others']):
        xx = lx + i * .095; yy = ly + .135; S.title(f, xx, yy, '●', 6.5, color=colors[nm]); S.title(f, xx + .012, yy + .001, nm, 5.8)
    S.frame(f, lx - .005, ly + .125, .475, .04, lw=.4)
    # f: Bennett decomposition between age groups (quantity vs composition), mean of sex groups
    S.label(f, .01, .80, 'f', 10); S.title(f, .045, .805, 'Factors decomposition', 7.5)
    g = pd.read_csv(DATA/'decomposition_pooled_means.csv').set_index('Age3')
    points = pd.read_csv(DATA/'decomposition_check.csv').set_index(['indicator','comparison'])
    for j, (m, name, col, unit) in enumerate([('Pfert', 'Mineral P fertilizer*', '#F29A3F', 'g P'), ('GHG', 'Greenhouse gas emissions', '#E84D50', 'kg CO$_2$e')]):
        a = S.ax(f, .115 + j * .155, .858, .11, .085); rows = []
        for aa, bb in [('Young', 'Mid'), ('Mid', 'Elderly')]:
            qa, qb = g.at[aa, 'g'], g.at[bb, 'g']; ia, ib = g.at[aa, m] / qa, g.at[bb, m] / qb
            qe, ce = (qb - qa) * (ia + ib) / 2, (ib - ia) * (qa + qb) / 2
            assert abs(qe + ce - (g.at[bb, m] - g.at[aa, m])) < 1e-9
            chk=points.loc[(m,f'{aa}->{bb}')]
            np.testing.assert_allclose([qe,ce,qe+ce],chk[['quantity_effect','composition_effect','total_difference']],atol=.0002)
            rows.append((chk.quantity_effect, chk.composition_effect))
        for k, (qe, ce) in enumerate(rows):
            a.barh(k + .17, ce, height=.3, color='#F4A6A0' if ce >= 0 else '#8EC9E2', ec='#555555', lw=.3)
            a.barh(k - .17, qe, height=.3, color='white' if qe >= 0 else '#8EC9E2', ec='#C0392B', lw=.5, hatch='/////')
        a.axvline(0, color='#555555', lw=.5); a.set_yticks([0, 1], ['Young→Mid-age', 'Mid-age→Elderly'] if j == 0 else ['', ''], fontsize=5.8)
        S.clean(a, ('bottom',)); a.tick_params(axis='x', labelsize=5.5); a.set_xlabel(unit, fontsize=5.5, labelpad=1)
        a.text(.5, 1.08, name, transform=a.transAxes, ha='center', va='bottom', color='white', fontsize=5.6, fontweight='bold', bbox=dict(boxstyle='square,pad=.25', fc=col, ec='none'))
    hs = [Rectangle((0, 0), 1, 1, fc='#F4A6A0', ec='#555555', lw=.3, label='Composition +'), Rectangle((0, 0), 1, 1, fc='#8EC9E2', ec='#555555', lw=.3, label='Composition −'),
          Rectangle((0, 0), 1, 1, fc='white', ec='#C0392B', hatch='/////', lw=.5, label='Quantity')]
    f.legend(handles=hs, loc='upper left', bbox_to_anchor=(.39, .135), fontsize=5.3, handlelength=1.1, handleheight=.7, labelspacing=.25, borderaxespad=0)
    points.reset_index().to_csv(out/'Figure_2f_decomposition.csv',index=False)
    labels.to_csv(out/'Figure_2a_plotted_ratios.csv')
    f.savefig(out/'Figure_2.pdf')
    plt.close(f)
