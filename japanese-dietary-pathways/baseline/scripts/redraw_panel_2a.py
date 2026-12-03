"""Redraw Fig. 2a and retain the reference image for panels b–f.

Run from the repository root: python baseline/scripts/redraw_panel_2a.py --baseline baseline --out output/panel2a
"""
import argparse
from pathlib import Path
from io import BytesIO
import hashlib
import numpy as np
import pandas as pd
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, Wedge
from matplotlib.textpath import TextToPath

W, H = 4200, 2819
FIG_W = 15.48 / 2.54
DPI = W / FIG_W
LEFT, TOP, SIDE = 16, 167, 1980
CLEAR = (0, 130, 2000, 2180)
BASE, SCALE = .282, .251
INDICATORS = [
    ('GHG', 'Greenhouse gas emissions', '#cf3c42', '#faeaea', 'climate'),
    ('Land', 'Cropland occupation', '#53945b', '#edf5ed', 'cropland'),
    ('Water', 'Blue water consumption', '#43a5d0', '#edf7fa', 'water'),
    ('Pfert', 'Mineral P fertilizer', '#ef882c', '#fff3e8', 'mineral_p'),
]
KEYS = pd.MultiIndex.from_product([['Female','Male'],['Young','Mid','Elderly']],names=['Gender','Age3'])

def polar(r, angle):
    t=np.deg2rad(angle)
    return r*np.sin(t), r*np.cos(t)

def elevated_color(color, white=.12):
    return tuple((1-white)*np.array(matplotlib.colors.to_rgb(color))+white)

def curved(ax, txt, at, rad, size, *, bold=False, color='#242424', tracking=.32):
    # Each letter remains an editable text object in the vector exports.
    fp=FontProperties(family='Arial', weight='bold' if bold else 'normal',size=size)
    measurer=TextToPath()
    widths=np.array([measurer.get_text_width_height_descent(s,fp,False)[0] for s in txt])
    centers=np.cumsum(widths+tracking)-.5*widths-tracking
    centers-=(widths.sum()+tracking*(len(txt)-1))/2
    points_per_unit=SIDE/DPI*72/2.05
    reverse=90<at<270
    angles=at+(-1 if reverse else 1)*np.rad2deg(centers/(rad*points_per_unit))
    for ch,ang in zip(txt,angles):
        if not ch.isspace():
            ax.text(*polar(rad,ang),ch,fontproperties=fp,color=color,ha='center',va='center',
                    rotation=180-ang if reverse else -ang,rotation_mode='anchor',zorder=10)

def chart(ax, ratios, budget):
    ax.set(xlim=(-1.025,1.025),ylim=(-1.025,1.025),aspect='equal')
    ax.set_axis_off()
    for j,(met,name,col,tint,bkey) in enumerate(INDICATORS):
        start=j*90
        ax.add_patch(Wedge((0,0),1.0,-start,90-start,width=.145,fc=tint,ec='none',zorder=0))
        curved(ax,name,start+45,.927,6.2,bold=True,tracking=.51)
        cur=budget[budget.indicator==bkey]
        for k,(key,val) in enumerate(ratios[met].items()):
            ang=start+(k+.5)*15; outer=BASE+SCALE*np.sqrt(val)
            rlo,rhi=90-ang-7.0,90-ang+7.0
            ax.add_patch(Wedge((0,0),outer,rlo,rhi,width=outer-BASE,fc=col if k<3 else elevated_color(col,.17),
                               ec='white',lw=.27,zorder=2))
            if k>=3:
                ax.add_patch(Wedge((0,0),outer,rlo,rhi,width=outer-BASE,fc='none',ec=matplotlib.colors.to_rgba('#342b27',.56),
                                   hatch='////',lw=0,zorder=3))
            age={'Elderly':'Older','Mid':'Mid','Young':'Young'}[key[1]]
            rotation=90-ang if ang<180 else 270-ang
            ax.text(*polar((BASE+outer)/2,ang),age,ha='center',va='center',rotation=rotation,
                    rotation_mode='anchor',fontsize=4.75,weight='bold',color='white',zorder=8)
            ax.text(*polar(outer+.037,ang),f'{val:.2f}',ha='center',va='center',
                    rotation=-ang if ang<90 or ang>270 else 180-ang,rotation_mode='anchor',
                    fontsize=4.9,color='#272727',bbox=dict(fc='white',ec='none',alpha=.9,pad=.12),zorder=9)
        for label,center in [('Female',start+22.5),('Male',start+67.5)]:
            curved(ax,label,center,.239,4.9,color='#313131',tracking=.10)
        for m in cur.itertuples():
            if 'Springmann' in m.source:
                ref=cur.loc[cur.source.str.contains('Lancet'),'value'].item()
                r=BASE+SCALE*np.sqrt(m.value/ref)
                a=np.linspace(start+.7,start+89.3,150)
                ax.plot(*polar(r,a),color='#282828',ls=(0,(.65,1.75)),lw=.64,zorder=5)
    for ang in (0,90,180,270):
        ax.plot([0,polar(1,ang)[0]],[0,polar(1,ang)[1]],color='#898989',ls=(0,(2,2)),lw=.35,zorder=1)
    for rad,col,lw in [(1,'#202020',.65),(.855,'#666666',.27),(BASE,'#888888',.30)]:
        ax.add_patch(Circle((0,0),rad,fc='none',ec=col,lw=lw,zorder=4))
    ax.add_patch(Circle((0,0),BASE+SCALE,fc='none',ec='#b61d25',lw=.62,ls=(0,(3,2)),zorder=4.5))
    curved(ax,'Reference budget',180,BASE+SCALE+.058,5.25,bold=True,color='#b61d25',tracking=.08)

def render(baseline,out):
    out.mkdir(parents=True,exist_ok=True)
    ref=baseline/'reference'/'Figure_2_reference.png'
    if hashlib.sha256(ref.read_bytes()).hexdigest()!='21bc797996f27f0a8f0446046f312c2e92616c26377c50fdd671180f6813822c':
        raise ValueError('Unexpected checksum for Figure_2_reference.png.')
    orig=Image.open(ref).convert('RGB')
    assert orig.size==(W,H)
    ratios=pd.read_csv(baseline/'data'/'footprint_ratio_labels.csv').set_index(['Gender','Age3']).loc[KEYS]
    totals=pd.read_csv(baseline/'data'/'baseline_footprints.csv').groupby(['Gender','Age3']).mean(numeric_only=True).loc[KEYS]
    budget=pd.read_csv(baseline/'data'/'central_budgets.csv')
    for key,_,_,_,bkey in INDICATORS:
        source='Gebara' if key=='GHG' else 'Lancet'
        refval=budget.loc[(budget.indicator==bkey)&budget.source.str.contains(source),'value'].item()
        np.testing.assert_allclose(totals['Pfert_primary' if key=='Pfert' else key]/refval,ratios[key],atol=.012,rtol=0)
    matplotlib.rcParams.update({'font.family':'Arial','svg.fonttype':'none','pdf.fonttype':42,'hatch.linewidth':.37,
                                'pdf.compression':9,'savefig.pad_inches':0})
    font_manager.findfont('Arial',fallback_to_default=False)
    # Render panel a at the reference image resolution.
    pf=plt.figure(figsize=(SIDE/DPI,SIDE/DPI),dpi=DPI,facecolor='white')
    chart(pf.add_axes([0,0,1,1]),ratios,budget)
    buf=BytesIO();pf.savefig(buf,format='png',dpi=DPI);buf.seek(0);tile=Image.open(buf).convert('RGB')
    if tile.size!=(SIDE,SIDE):raise ValueError(tile.size)
    plt.close(pf)
    bg=orig.copy();bg.paste('white',CLEAR)
    rendered=bg.copy();rendered.paste(tile,(LEFT,TOP));rendered.save(out/'Figure_2.png',dpi=(DPI,DPI))
    full=plt.figure(figsize=(FIG_W,FIG_W*H/W),dpi=125,facecolor='white')
    a=full.add_axes([0,0,1,1]);a.imshow(bg,interpolation='none',aspect='auto');a.axis('off')
    chart(full.add_axes([LEFT/W,(H-TOP-SIDE)/H,SIDE/W,SIDE/H]),ratios,budget)
    for ext in ['pdf','svg']:full.savefig(out/f'Figure_2.{ext}',dpi=DPI)
    plt.close(full)
    v=np.array(rendered);o=np.array(orig);x0,y0,x1,y1=CLEAR
    v[y0:y1,x0:x1]=o[y0:y1,x0:x1];assert np.array_equal(v,o)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    render(args.baseline,args.out)
