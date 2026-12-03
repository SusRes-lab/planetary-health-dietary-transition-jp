from pathlib import Path

import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Ellipse, Patch, Rectangle
from matplotlib.ticker import MaxNLocator, PercentFormatter
import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator

INPUTS = Path(__file__).resolve().parents[1] / 'data'
FONT = 10
FRAME = 0.8
ORIGINAL_HEIGHT = 15.1
COST_ROW_EXTRA_HEIGHT = 0.25
CANVAS = (11.8, ORIGINAL_HEIGHT + COST_ROW_EXTRA_HEIGHT)
RING_FULL_COST = 2000
AGES = ['20-29','30-39','40-49','50-59','60-69','70+']
AGE_COLOURS = ['#FFA060','#F9DB63','#D32E34','#E99BDB','#7EC5EA','#4388CF']
COST_CATEGORIES = ['Body-building','Energy-giving','Body-regulating','Other foods']
COST_COLOURS = ['#E52E33','#FFC300','#4AA52C','#B5B5B5']

mpl.rcParams.update({
    'font.family':['Arial','DejaVu Sans'], 'font.size':FONT, 'axes.labelsize':FONT,
    'axes.titlesize':FONT, 'xtick.labelsize':FONT, 'ytick.labelsize':FONT,
    'legend.fontsize':FONT, 'legend.frameon':False, 'axes.linewidth':FRAME, 'xtick.major.width':FRAME,
    'ytick.major.width':FRAME, 'axes.spines.top':False, 'axes.spines.right':False,
    'pdf.fonttype':42, 'svg.fonttype':'none', 'svg.image_inline':True,
    'savefig.facecolor':'white', 'figure.facecolor':'white'
})

annual = pd.read_csv(INPUTS / 'food_intake_annual.csv')
annual_keys = ['sex', 'age', 'food_group', 'component']
intake = annual.groupby(annual_keys, as_index=False)['mean'].mean()
assert annual.groupby(annual_keys).year.nunique().eq(9).all()
food_mapping = pd.read_csv(INPUTS / 'three_color_mapping.csv')
scores = pd.read_csv(INPUTS / 'annual_scores.csv')
nbs = scores
nutrients = pd.read_csv(INPUTS / 'nutrient_contrasts.csv')
from scipy.stats import linregress
fits = {name: linregress(scores.QI_common22, scores[name])
        for name in ['energy_adequacy', 'fat_DI', 'sodium_DI']}
regressions = pd.DataFrame({key: dict(intercept=fit.intercept, slope=fit.slope, R2=fit.rvalue**2)
                           for key,fit in fits.items()}).T
prices = pd.read_csv(INPUTS / 'retail_cost.csv')
costs = {key: prices[prices.sex.eq(sex)].set_index('age').loc[AGES]
         for key, sex in [('b','Female'),('c','Male')]}
assert np.allclose(prices[COST_CATEGORIES].sum(axis=1), prices.total_cost)

def label(fig, r, letter):
    fig.text(r[0]+.008,r[1]+r[3]-.004,letter,weight='bold',fontsize=18,va='top')

def axes(fig,r,local,gid):
    x,y,w,h = r
    l,b,aw,ah = local
    ax = fig.add_axes([x+w*l,y+h*b,w*aw,h*ah])
    ax.set_gid(gid)
    ax.tick_params(length=2.7,pad=3,width=FRAME)
    return ax

def note(fig,r,x,y,text):
    return fig.text(r[0]+x*r[2],r[1]+y*r[3],text,va='bottom')

def panel_a(fig,r,show_sd=False):
    label(fig,r,'a')
    groups = ['Body-building foods','Energy-giving foods','Body-regulating foods']
    banners = ['#C90000','#EE702D','#006633']
    x = np.r_[np.arange(6), np.arange(6)+6.8]
    order = [(sex,age) for sex in ['Male','Female'] for age in AGES]
    for k,(group,banner) in enumerate(zip(groups,banners)):
        left = .051+k*.320
        ax = axes(fig,r,[left,.252,.280,.535],f'panel-a-food-group-{k+1}')
        subset = intake[intake.food_group.eq(group)]
        bottom = np.zeros(12)
        for row in food_mapping[food_mapping.food_group.eq(group)].itertuples():
            component = subset[subset.component.eq(row.component)].set_index(['sex','age'])
            values = component.loc[order,'mean'].to_numpy()
            ax.bar(x,values,bottom=bottom,width=.7,color=row.color,label=row.component)
            bottom += values
        if show_sd:
            yearly_totals = annual[annual.food_group.eq(group)].groupby(['sex','age','year'])['mean'].sum()
            sd = yearly_totals.groupby(level=['sex','age']).std().reindex(order)
            np.testing.assert_allclose(bottom, yearly_totals.groupby(level=['sex','age']).mean().reindex(order))
            ax.errorbar(x, bottom, yerr=sd, fmt='none', ecolor='#555555', capsize=2, lw=.8)
        ax.set(ylim=(0,650),yticks=[0,200,400,600],ylabel='Food intake (g/day)')
        ax.yaxis.labelpad = 3
        ax.set_xticks(x,AGES*2,rotation=90)
        ax.tick_params(axis='x',length=0,pad=3)
        for xpos,sex in [(2.5,'Male'),(9.3,'Female')]:
            ax.text(xpos,.016,sex,transform=ax.get_xaxis_transform(),ha='center',va='bottom',color='white',
                    bbox=dict(facecolor='black',edgecolor='black',linewidth=FRAME,pad=3))
        ax.legend(loc='upper left',bbox_to_anchor=(-.018,-.205),ncol=2,
                  handlelength=.85,handletextpad=.45,columnspacing=1.1)
        header = axes(fig,r,[left,.812,.280,.151],f'panel-a-heading-{k+1}')
        header.axis('off')
        header.add_patch(Rectangle((.24,0),.76,1,color=banner,linewidth=0))
        header.text(.62,.50,group,ha='center',va='center',color='white',fontsize=13.5,weight='bold')
        for j,c in enumerate(['#FFE59B','#D9EFCF','#F8CCC5']):
            header.add_patch(Rectangle((.012+(j%2)*.112,.020+(j//2)*.52),.095,.45,color=c,linewidth=0))
        header.text(.168,.748,'BER'[k],ha='center',va='center',fontsize=14,weight='bold',color='white',
                    bbox=dict(facecolor=banner,edgecolor='black',linewidth=FRAME,boxstyle='square,pad=.15'))

def food_cost(fig,r,letter):
    label(fig,r,letter)
    values = costs[letter]
    is_female = letter == 'b'
    colours = (
        ['#F1C9C0','#E8A89B','#DA887B','#C66C61','#AA5249','#883C35'] if is_female
        else ['#BFE6F0','#92D2E5','#64BDD6','#3CA1BE','#2183A3','#126780']
    )
    note(fig,r,.100,.936,'Female (2019)' if is_female else 'Male (2019)').set_weight('bold')
    note(fig,r,.056,.855,'Ingredient cost (JPY/person/day)')
    note(fig,r,.574,.855,'Cost share by food type')
    x = np.arange(len(AGES))

    # Fit the two plot areas to the visible outer ring diameter in physical units.
    radii = .37 + .128*x
    limit = 1.035
    ring_width = .296
    ring_height = ring_width*(r[2]*fig.get_figwidth())/(r[3]*fig.get_figheight())
    share_height = ring_height*radii[-1]/limit
    plot_top = .807
    plot_bottom = plot_top-share_height
    centre = (plot_top+plot_bottom)/2
    ring = axes(fig,r,[.036,centre-ring_height/2,ring_width,ring_height],f'panel-{letter}-cost-rings')
    ring.set_axis_off()
    for radius,cost,colour in zip(radii,values['total_cost'],colours):
        assert 0 < cost < RING_FULL_COST
        ring.pie([cost,RING_FULL_COST-cost],radius=radius,startangle=90,counterclock=False,
                 colors=[colour,'#F0F0F0'],
                 wedgeprops={'width':.111,'edgecolor':'white','linewidth':.48})
    ring.set_xlim(-limit,limit)
    ring.set_ylim(-limit,limit)
    note(fig,r,.057,plot_bottom-.068,'Full ring = JPY 2,000')

    key = axes(fig,r,[.346,centre-.174,.165,.348],f'panel-{letter}-ring-values')
    key.set_axis_off()
    for i,(age,cost,colour) in enumerate(zip(AGES,values['total_cost'],colours)):
        yy = .93 - i*.170
        key.add_patch(Rectangle((0,yy-.034),.107,.068,color=colour,linewidth=0))
        key.text(.166,yy,age,va='center')
        key.text(1,yy,f'{cost:,.0f}',ha='right',va='center')

    share = values[COST_CATEGORIES].div(values['total_cost'],axis=0)*100
    assert np.allclose(share.sum(axis=1),100)
    ax = axes(fig,r,[.580,plot_bottom,.321,share_height],f'panel-{letter}-food-share')
    bottom = np.zeros(len(AGES))
    for category,colour in zip(COST_CATEGORIES,COST_COLOURS):
        ax.bar(x,share[category],bottom=bottom,color=colour,width=.44)
        bottom += share[category].to_numpy()
    ax.set(ylim=(0,100),yticks=[0,50,100],xlim=(-.52,len(AGES)-.48))
    ax.yaxis.set_major_formatter(PercentFormatter(100,decimals=0))
    ax.set_xticks(x,AGES,rotation=45,ha='right',rotation_mode='anchor')
    ax.tick_params(axis='x',length=0)

    fig.legend(handles=[Patch(facecolor=c,label=g) for c,g in zip(COST_COLOURS,COST_CATEGORIES)],
               loc='center',bbox_to_anchor=(r[0]+r[2]*.50,r[1]+r[3]*.152),
               ncol=4,handlelength=.8,handletextpad=.4,columnspacing=.9)

def panel_d(fig,r):
    label(fig,r,'d')
    ax = axes(fig,r,[.13,.124,.821,.817],'panel-d-qi-di')
    for age,colour in zip(AGES,AGE_COLOURS):
        for sex,marker,linestyle in [('Female','o','-'),('Male','s','--')]:
            group = scores[(scores.age==age)&(scores.sex==sex)]
            q,d = group.QI_common22,group.DI
            ax.scatter(q,d,s=14,facecolors='none' if sex=='Female' else colour,
                       edgecolors=colour,marker=marker,lw=FRAME)
            eigenvalues,eigenvectors = np.linalg.eigh(np.cov(q,d))
            order = np.argsort(eigenvalues)[::-1]
            v,w = eigenvalues[order],eigenvectors[:,order]
            angle = np.degrees(np.arctan2(w[1,0],w[0,0]))
            ax.add_patch(Ellipse((q.mean(),d.mean()),2*np.sqrt(v[0]),2*np.sqrt(v[1]),angle=angle,
                                 fill=False,edgecolor=colour,lw=FRAME,ls=linestyle))
    ax.set(xlabel='QI',ylabel='DI (higher = less favorable)',
           xlim=(1,scores.QI_common22.max()+.08),ylim=(1,scores.DI.max()+.58),
           xticks=[1,1.1,1.2,1.3,1.4,1.5],yticks=[1,1.2,1.4,1.6,1.8])
    handles = [Line2D([],[],color=c,marker='o',lw=0,label=a,ms=4) for a,c in zip(AGES,AGE_COLOURS)]
    sex_handles = [
        Line2D([],[],color='black',marker='o',markerfacecolor='white',lw=FRAME,label='Female'),
        Line2D([],[],color='black',marker='s',ls='--',lw=FRAME,label='Male')
    ]
    sex_legend = ax.legend(handles=sex_handles,loc='upper left',bbox_to_anchor=(.163,.57),
                           ncol=2,columnspacing=.8,handlelength=2,handletextpad=.4)
    ax.legend(handles=handles,loc='upper left',bbox_to_anchor=(.163,1),
                           ncol=2,columnspacing=.8,handletextpad=.3)
    ax.add_artist(sex_legend)
    ax.text(.175,.484,'Ellipses: annual spread (1 SD)',transform=ax.transAxes,va='top')

    inset = axes(fig,r,[.594,.602,.356,.320],'panel-d-nbs-inset')
    for age,colour in zip(AGES,AGE_COLOURS):
        for sex,linestyle in [('Female','-'),('Male','--')]:
            series = nbs[(nbs.age==age)&(nbs.sex==sex)].sort_values('year')
            years = series.year.to_numpy()
            observed = series.NBS_common22_percent.to_numpy()
            samples = np.unique(np.r_[years,np.linspace(years[0],years[-1],241)])
            smooth = PchipInterpolator(years,observed)(samples)
            inset.plot(samples,smooth,color=colour,ls=linestyle,
                       lw=1.15,gid=f'nbs-{age}-{sex.lower()}')
    inset.set(xlim=(2010.6,2019.4),ylim=(91.0,100.4),xticks=[2011,2015,2019],yticks=[92,96,100])
    inset.set_title('NBS by age and sex',pad=4)
    for side in ['top','right']:
        inset.spines[side].set_visible(True)

def panel_e(fig,r):
    label(fig,r,'e')
    names = ['Energy','Dietary fiber','Calcium','Magnesium','Vitamin C','Vitamin D']
    ax = axes(fig,r,[.114,.321,.583,.518],'panel-e-nutrients')
    ax.axhline(1,color='#999999',ls=':',lw=FRAME)
    for offset,group,colour in [(-.10,'Young','#CFAADC'),(.10,'Others','#79458B')]:
        z = nutrients[(nutrients.contrast=='Young')&(nutrients.group==group)].set_index('nutrient').loc[names]
        ax.errorbar(np.arange(6)+offset,z['mean'],yerr=z.sd,fmt='o',ms=4,color=colour,
                    ecolor='#999999',elinewidth=FRAME,capsize=0,label=group)
    ax.set_xticks(range(6),['Energy','Total fiber','Calcium','Magnesium','Vitamin C','Vitamin D'],
                  rotation=36,ha='right',rotation_mode='anchor')
    ax.set_ylabel('Reference ratio')
    ax.set_title('Young (20–39) vs. others',pad=5)
    ax.legend(loc='upper left',handletextpad=.45,labelspacing=.27)

    ax = axes(fig,r,[.813,.321,.155,.518],'panel-e-sodium')
    z = nutrients[(nutrients.nutrient=='Sodium')&(nutrients.contrast=='Elderly')].set_index('group').loc[['Elderly','Others']]
    for i,(_,value) in enumerate(z.iterrows()):
        ax.errorbar(i,value['mean'],yerr=value.sd,fmt='o',ms=4,color=['#087CA0','#59C8EB'][i],
                    ecolor='#999999',elinewidth=FRAME,capsize=0)
    ax.set_xticks([0,1],['60+','Others'],rotation=36,ha='right',rotation_mode='anchor')
    ax.set(xlim=(-.82,1.82),ylabel='Sodium DI',yticks=[1.60,1.65,1.70,1.75,1.80])
    ax.set_title('Elderly',pad=5)
    note(fig,r,.114,.043,'Whiskers: SD across age–sex–year mean diets')

def panel_f(fig,r):
    label(fig,r,'f')
    variables = [('energy_adequacy','Energy ratio'),('fat_DI','Fat DI'),('sodium_DI','Sodium DI')]
    for k,(name,title) in enumerate(variables):
        ax = axes(fig,r,[.113+k*.304,.219,.239,.589],f'panel-f-{name}')
        for age,colour in zip(AGES,AGE_COLOURS):
            for sex,marker in [('Female','o'),('Male','s')]:
                z = scores[(scores.age==age)&(scores.sex==sex)]
                ax.scatter(z.QI_common22,z[name],s=5,c=colour,marker=marker,alpha=.8,lw=0)
        rr = regressions.loc[name]
        x = np.linspace(scores.QI_common22.min(),scores.QI_common22.max(),100)
        ax.plot(x,rr.intercept+rr.slope*x,color='#F17737',lw=1.1)
        ax.set_title(title,y=1.23,pad=0)
        props = dict(transform=ax.transAxes,va='bottom')
        ax.text(0,1.105,f'R² = {rr.R2:.2f}',**props)
        ax.text(0,1.005,f'Slope = {rr.slope:.2f}',**props)
        ax.set_xlabel('QI',labelpad=2)
        ax.set_xticks([1.2,1.4])
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4,steps=[1,2,2.5,5,10]))

PANELS = {'a':panel_a,'b':lambda f,r:food_cost(f,r,'b'),'c':lambda f,r:food_cost(f,r,'c'),
          'd':panel_d,'e':panel_e,'f':panel_f}
ORIGINAL_RECTS = {'a':[.015,.613,.97,.377],'b':[.015,.387,.485,.226],'c':[.500,.387,.485,.226],
                  'd':[.015,.015,.530,.372],'e':[.545,.203,.440,.184],'f':[.545,.015,.440,.185]}
ORIGINAL_BORDERS = [(.015,.015,.985,.015),(.015,.613,.985,.613),(.015,.387,.985,.387),
                    (.015,.015,.015,.613),(.985,.015,.985,.613),(.500,.387,.500,.613),
                    (.545,.015,.545,.387)]

def final_y(y):
    extra = COST_ROW_EXTRA_HEIGHT if y >= .613 - 1e-9 else 0
    return (y * ORIGINAL_HEIGHT + extra) / CANVAS[1]

RECTS = {
    letter:[x,final_y(y),width,final_y(y+height)-final_y(y)]
    for letter,(x,y,width,height) in ORIGINAL_RECTS.items()
}
BORDERS = [(x0,final_y(y0),x1,final_y(y1)) for x0,y0,x1,y1 in ORIGINAL_BORDERS]

def render(out):
    fig = plt.figure(figsize=CANVAS)
    for letter, rect in RECTS.items():
        PANELS[letter](fig, rect)
    for x0,y0,x1,y1 in BORDERS:
        fig.add_artist(Line2D([x0,x1],[y0,y1],transform=fig.transFigure,color='black',lw=FRAME))
    fig.savefig(out/'Figure_1.pdf')
    plt.close(fig)
    fig = plt.figure(figsize=(12,4.6))
    panel_a(fig,[0,0,1,1],show_sd=True)
    fig.text(.99,.012,'Whiskers: SD of annual group means (2011–2019)',ha='right',fontsize=8)
    fig.savefig(out/'Supplementary_Figure_1.pdf')
    plt.close(fig)
    group = annual.groupby(['food_group','sex','age','year'], as_index=False)['mean'].sum()
    group.groupby(['food_group','sex','age'])['mean'].agg(['mean','std','count']).to_csv(out/'Supplementary_Figure_1_mean_and_sd.csv')
    regressions.rename_axis('outcome').to_csv(out/'Figure_1f_regressions.csv')
