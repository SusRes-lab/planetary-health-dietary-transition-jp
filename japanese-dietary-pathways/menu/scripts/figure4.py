"""Figure 4: recipe-based menus for the nine pathways (one-day and seven-day models), style of Figs 1-3.

a  for each sex-age group and pathway: menu meeting the nutrition and environment conditions found for a single
   day (filled), only for a seven-day rotation (open), or not found (cross)
b  seven-day menus: change in GHG, cropland, blue water and mineral P relative to the group's 2019 diet
c  seven-day menus: change in NBS (points) and in food cost (%)
Source: results/day_week_by_cell.csv
"""
import os
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get('MENU_OUTPUT', HERE / 'output')); OUT.mkdir(exist_ok=True, parents=True)
plt.rcParams.update({'font.family': ['Arial', 'DejaVu Sans'], 'svg.fonttype': 'none', 'pdf.fonttype': 42,
                     'axes.unicode_minus': True, 'font.size': 6.5, 'savefig.facecolor': 'white',
                     'axes.linewidth': .6, 'xtick.major.width': .6, 'ytick.major.width': .6,
                     'xtick.major.size': 2, 'ytick.major.size': 2})
FS = 6.5; BLUE, RED, GREY = '#2C7BB6', '#D73027', '#9A9A9A'
m = pd.read_csv(Path(os.environ.get('MENU_RESULTS', HERE / 'results')) / 'day_week_by_cell.csv')
order = ['Ani-25', 'Ani-50', 'Ani-75', 'Ani-100', 'PSC', 'VGT', 'VGN', 'WSK', 'Flex']
ages = ['20-29', '30-39', '40-49', '50-59', '60-69', '70+']
groups = [('女', a) for a in ages] + [('男', a) for a in ages]
glab = [a.replace('-', '–').replace('70+', '≥70') for a in ages] * 2
m['state'] = np.select([m.NE == 'Y', m.wk == 'Y'], ['day', 'week'], 'none')
fig = plt.figure(figsize=(159.2 / 25.4, 118 / 25.4))

# a ---------------------------------------------------------------------------------------------
ax = fig.add_axes([0.085, 0.545, 0.80, 0.36])
for yi, sc in enumerate(order):
    for xi, (s, a) in enumerate(groups):
        st = m[(m.scenario == sc) & (m.sex == s) & (m.age == a)].state.iloc[0]
        if st == 'day': ax.plot(xi, yi, 'o', ms=5.2, mfc='black', mec='black', mew=.7)
        elif st == 'week': ax.plot(xi, yi, 'o', ms=5.2, mfc='white', mec='black', mew=.9)
        else: ax.plot(xi, yi, 'x', ms=3.6, mec=GREY, mew=.8)
ax.set_xlim(-.6, 11.6); ax.set_ylim(len(order) - .4, -.6)
ax.set_yticks(range(len(order))); ax.set_yticklabels(order, fontsize=FS)
ax.set_xticks(range(12)); ax.set_xticklabels(glab, fontsize=FS, rotation=0)
ax.axvline(5.5, color='black', lw=.6)
ax.text(2.5, -1.05, 'Women', ha='center', fontsize=FS); ax.text(8.5, -1.05, 'Men', ha='center', fontsize=FS)
ax.tick_params(length=0); [sp.set_visible(False) for sp in ax.spines.values()]
for yi in range(len(order)): ax.axhline(yi, color='#EEEEEE', lw=.5, zorder=0)
count = m[m.state != 'none'].groupby('scenario').size().reindex(order).fillna(0).astype(int)
for yi, sc in enumerate(order): ax.text(12.1, yi, f'{count[sc]}/12', va='center', fontsize=FS)
lg = fig.add_axes([0.085, 0.935, 0.90, 0.05]); lg.axis('off'); lg.set_xlim(0, 1); lg.set_ylim(0, 1)
for k, (mk, mf, mc, s_, x) in enumerate([('o', 'black', 'black', 'Conditions met in a single day', 0.0), ('o', 'white', 'black', 'Met as the seven-day mean', 0.27),
                                         ('x', 'none', GREY, 'No menu found', 0.51)]):
    lg.plot(x + .01, .5, mk, ms=5.2 if mk == 'o' else 3.6, mfc=mf, mec=mc, mew=.8); lg.text(x + .025, .5, s_, va='center', fontsize=FS)

# b, c ------------------------------------------------------------------------------------------
ok = ['Ani-25', 'Ani-50', 'Ani-75', 'PSC', 'WSK', 'Flex']
y = m[(m.wk == 'Y') & m.scenario.isin(ok)].copy()
y['dNBS'] = y.NBS - y.NBS2019; y['dcost'] = 100 * (y.cost / y.cost2019 - 1)
cols = [('GHG_pct', 'GHG emissions (%)'), ('Land_pct', 'Cropland (%)'), ('Water_pct', 'Blue water (%)'), ('P_pct', 'Mineral P (%)'),
        ('dNBS', 'NBS (points)'), ('dcost', 'Food cost (%)')]
x0, wdt, gap = 0.085, 0.125, 0.024
rng = np.random.default_rng(3)
axes = []
for k, (c, lab) in enumerate(cols):
    left = x0 + k * (wdt + gap) + (0.03 if k >= 4 else 0)
    a = fig.add_axes([left, 0.10, wdt, 0.33]); axes.append(a)
    for yi, sc in enumerate(ok):
        v = y[y.scenario == sc][c].to_numpy()
        col = BLUE if c != 'dNBS' else RED
        if c in ('dNBS',): col = BLUE
        cc = np.where(v < 0, BLUE, RED) if c != 'dNBS' else np.where(v >= 0, BLUE, RED)
        a.scatter(v, yi + rng.uniform(-.18, .18, len(v)), s=5, c=cc, alpha=.75, lw=0)
        if len(v): a.plot([np.median(v)] * 2, [yi - .32, yi + .32], color='black', lw=1.1)
    a.axvline(0, color='black', lw=.6)
    a.set_ylim(len(ok) - .5, -.5); a.set_yticks(range(len(ok)))
    a.set_yticklabels(ok if k == 0 else [], fontsize=FS)
    a.set_xlabel(lab, fontsize=FS, labelpad=2); a.tick_params(labelsize=FS)
    for sp in ['top', 'right']: a.spines[sp].set_visible(False)
axes[0].set_xlim(-25, 2); axes[1].set_xlim(-6, 1); axes[2].set_xlim(-18, 1); axes[3].set_xlim(-22, 1)
axes[4].set_xlim(-.5, 6.5); axes[5].set_xlim(-12, 24)
fig.text(0.008, 0.93, 'a', fontsize=10, fontweight='bold', va='top')
fig.text(0.008, 0.475, 'b', fontsize=10, fontweight='bold', va='top')
fig.text(x0 + 4 * (wdt + gap) + 0.03 - 0.035, 0.475, 'c', fontsize=10, fontweight='bold', va='top')
for ext in ['png', 'pdf', 'svg']: fig.savefig(OUT / f'Figure_4.{ext}', dpi=600)
src = m.loc[m.scenario.isin(order), ['sex', 'age', 'scenario', 'state', 'NE', 'wk', 'NBS', 'NBS2019', 'cost', 'cost2019', 'GHG_pct', 'Land_pct', 'Water_pct', 'P_pct', 'salt_g', 'distinct_dishes', 'short']]
src['sex'] = src.sex.map({'女': 'Women', '男': 'Men'})
src.to_csv(OUT / 'Figure_4_source_data.csv', index=False, encoding='utf-8-sig')
print(count.to_dict())
