from matplotlib.patches import Rectangle
import matplotlib.pyplot as plt
import numpy as np

def ax(f, x, y, w, h, **kw):
    """Axes from top-left fractions (x, y, w, h) of the figure."""
    return f.add_axes([x, 1 - y - h, w, h], **kw)

def label(f, x, y, s, size=10, **kw):
    return f.text(x, 1 - y, s, fontsize=size, fontweight='bold', va='top', ha='left', **kw)

def title(f, x, y, s, size=8, **kw):
    return f.text(x, 1 - y, s, fontsize=size, va='top', ha='left', **kw)

def frame(f, x, y, w, h, lw=.8, fc='none', z=0):
    f.patches.append(Rectangle((x, 1 - y - h), w, h, transform=f.transFigure, fill=fc != 'none', facecolor=fc, edgecolor='black' if fc == 'none' else 'none', lw=lw, zorder=z))

def clean(a, keep=('left', 'bottom')):
    for s in ['top', 'right', 'left', 'bottom']:
        a.spines[s].set_visible(s in keep)
    a.tick_params(length=2, width=.5, pad=1.5)

FG = {  # three-colour food classification, bottom-to-top stacking order
 'Body-building': [('Meat', range(61, 70), '#C93022'), ('Seafood', range(48, 61), '#5BC2E7'), ('Eggs', [70], '#E04B4B'),
                   ('Soy products', range(18, 24), '#FB8C7C'), ('Milk and dairy products', range(71, 76), '#FDB9A6')],
 'Energy-giving': [('Rice', [1, 2, 3], '#EC6E2E'), ('Bread', [4, 5], '#F28C3A'), ('Noodle', range(6, 13), '#FBAE2A'),
                   ('Tuber or starchy vegetables', range(13, 17), '#FDE3D3'), ('Oil', range(76, 81), '#FFD86B'), ('Sugar', [17], '#FFF04D')],
 'Body-regulating': [('Vegetables', range(25, 39), '#3E9B2A'), ('Mushrooms', [46], '#7CCB5A'), ('Fruits', range(39, 46), '#B6E3A0')]}
FINE = [(n, list(ids), c) for g in FG.values() for n, ids, c in g]
FINE += [('Seasonings', list(range(92, 99)), '#9C8FB5'), ('Snacks', list(range(81, 86)), '#C9B8DA'), ('Beverages', [89, 90, 91], '#B9A4D3'),
         ('Alcohol', [86, 87, 88], '#7E6B9A'), ('Others', [24, 44, 47], '#DDD5E6')]
FINE[FINE.index(next(x for x in FINE if x[0] == 'Vegetables'))] = ('Vegetables', list(range(25, 39)) + [47], '#3E9B2A')
FINE[-1] = ('Others', [24], '#DDD5E6')
def curved(a, text, theta_mid, r, size=7.5, spacing=.052, color='black'):
    n = len(text); th0 = theta_mid - spacing * (n - 1) / 2; bottom = np.cos(theta_mid) < 0
    chars = text[::-1] if bottom else text
    for i, ch in enumerate(chars):
        th = th0 + i * spacing; deg = -np.degrees(th)
        a.text(th, r, ch, rotation=deg + (180 if bottom else 0), ha='center', va='center', fontsize=size, color=color, fontweight='bold')

