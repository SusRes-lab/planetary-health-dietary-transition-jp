"""Rebuild published baseline tables and plot the earlier uncorrected phosphorus diagnostic."""
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

DATA = Path(__file__).resolve().parents[1] / 'data'
AGES = ['20-29','30-39','40-49','50-59','60-69','70+']
SCENARIOS = ['Ani-25','Ani-50','Ani-75','Ani-100','Flex','PSC','VGT','VGN','WSK','Original']
COLORS = ['#8DD3D1','#4B88B0','#2c7a7b','#0b2b3c','#C0D1A3','#FFC000','#E97132','#B54B4A','#762962','#9e9e9e']

def age_label(value):
    return '≥70' if value == '70+' else value.replace('-','–')

def table1():
    refs = pd.read_csv(DATA/'reference_intakes_2019.csv')
    assert len(refs)==22*12
    rows = []
    for nutrient, block in refs.groupby('nutrient',sort=False):
        name = {'Thiamin':'Vitamin B1 (thiamin)', 'Riboflavin':'Vitamin B2 (riboflavin)'}.get(nutrient,nutrient)
        unit = 'mg NE' if nutrient=='Niacin equivalents' else block.unit.iloc[0]
        rows.append((name,unit,block.set_index(['age','sex']).reference,2))
    energy = refs[['age','sex','energy_reference']].drop_duplicates()
    rows.append(('Reference energy','kcal',energy.set_index(['age','sex']).energy_reference,1))
    output = []
    for name,unit,values,places in rows:
        def format_value(age,sex):
            return f'{values.at[age,sex]:.{places}f}'.rstrip('0').rstrip('.')
        output.append([name,unit]+[f'{format_value(age,"Female")} / {format_value(age,"Male")}' for age in AGES])
    return pd.DataFrame(output,columns=['Nutrient','Unit']+[age_label(a) for a in AGES])

def table2():
    c = pd.read_csv(DATA/'climate_budget_options.csv')
    annual = c.Global*c.Food_share
    np.testing.assert_allclose(annual,c.Food_sector_annual)
    pop = 7794798739
    daily = annual / (365*pop)
    np.testing.assert_allclose(daily,c.SOS_2020)
    cn = ['2 °C, EAT–Lancet option','1.5 °C, P1','1.5 °C, P2','2 °C, P1','2 °C, P2','350 ppm, P1','350 ppm, P2']
    rows = [[f'Climate, {cn[i]} Gebara 2025 G{i+5}',f'{v.Global/1e12:.3f} Gt CO2e/yr',f'{v.Food_share:.2%}',f'{annual[i]/1e12:.3f} Gt CO2e/yr',f'{daily[i]:.3f} kg CO2e'] for i,v in c.iterrows()]
    for text,desc,k in [('displayed mean Gebara 2025 G12','Seven options above',0),('all-GHG sensitivity Gebara 2025 G6–G11','Six all-GHG options',1)]:
        rows.append(['Climate, '+text,desc,'Mean of allocated budgets',f'{annual[k:].mean()/1e12:.3f} Gt CO2e/yr',f'{daily[k:].mean():.3f} kg CO2e'])
    # area (million km²), blue water (km³/year), mineral phosphorus (Tg P/year).
    options = [
        ('Cropland, EAT–Lancet 2019','13.0 million km2','Food production','13.0 million km2',13e12,'m2·year'),
        ('Cropland, Springmann 2018','12.6 million km2','Cropland in food model','12.6 million km2',12.6e12,'m2·year'),
        ('Blue water, EAT–Lancet 2019','2,800 km3/yr','≈90% for food','2,500 km3/yr',2500e9,'m3'),
        ('Blue water, Springmann 2018','2,800 km3/yr','≈71% for agriculture','1,980 km3/yr',1980e9,'m3'),
        ('Mineral P, EAT–Lancet 2019','8 Tg P/yr','Food production','8 Tg P/yr',8e12,'g P'),
        ('Mineral P, Springmann 2018','16 Tg P/yr','Food production','16 Tg P/yr',16e12,'g P')]
    for title,original,allocation,budget,quantity,unit in options:
        rows.append([title,original,allocation,budget,f'{quantity/(365*pop):.3f} {unit}'])
    checks = pd.read_csv(DATA/'central_budgets.csv')
    np.testing.assert_allclose([daily.mean()]+[q/(365*pop) for *_,q,u in options],checks.value)
    return pd.DataFrame(rows,columns=['Control variable and source','Original annual budget or area','Sector allocation','Food or agriculture budget','Daily per-person value'])

def table3():
    # Each published row was independently rounded, including the three pooled rows.
    df=pd.read_csv(DATA/'beverage_contributions.csv',dtype=str)
    df.columns=['NHNS category','Mean intake (g/day)','Mean footprint (kg CO2e/day)','Mean share of diet GHG (%)']
    return df

def table10():
    df = pd.read_csv(DATA/'baseline_phosphorus.csv')
    assert len(df)==12 and df.NHNS_year.eq(2019).all()
    orig,corr=df.columns[-2:]
    rows=[[age_label(r.age_years),r.sex,f'{r[orig]:.3f}',f'{r[corr]:.3f}'] for _,r in df.iterrows()]
    rows.append(['Mean','All groups',f'{df[orig].mean():.3f}',f'{df[corr].mean():.3f}'])
    return pd.DataFrame(rows,columns=['Age (years)','Sex','Original (g P per person per day)','Corrected (g P per person per day)'])

def plot_s7(out):
    data=pd.read_csv(DATA/'diagnostic_phosphorus.csv').replace({'Scenario':{'WASHOKU':'WSK'}})
    assert data.profiles.eq(12).all() and len(data)==10
    # The early diagnostic uses the published 0.0016 kg P equivalent/day reference.
    budget=0.0016
    ratios=data.set_index('Scenario')[['P','P_low','P_high','EF35','EF35_held']].reindex(SCENARIOS)/budget
    ratios.to_csv(out/'Supplementary_Figure_7a_ratios.csv')
    fractions=np.array([0,.25,.5,.75,1])
    lines=pd.DataFrame({s: fractions*ratios.at[s,'P'] for s in SCENARIOS},index=fractions)
    lines.rename_axis('fraction_assigned_to_freshwater').to_csv(out/'Supplementary_Figure_7b_ratios.csv')
    fig,(left,right)=plt.subplots(1,2,figsize=(7.2,4.2))
    for i,(label,color) in enumerate(zip(SCENARIOS,COLORS)):
        v=ratios.loc[label]
        left.barh(i,v.P,color=color,height=.65)
        left.errorbar(v.P,i,xerr=[[v.P-v.P_low],[v.P_high-v.P]],fmt='none',ecolor='black',capsize=2,lw=.7)
        left.plot(v.EF35,i,marker='D',ms=4,mfc='white',mec='black',ls='none',label='IDEA 3.5 EF3.1' if i==0 else None)
        right.plot(fractions,lines[label],color=color,label=label,lw=1.3)
    left.set_yticks(range(len(SCENARIOS)),SCENARIOS)
    left.invert_yaxis()
    left.axvline(1,color='black',ls='--',lw=.8)
    left.set(xlabel='Ratio to central phosphorus SOS',title='a   Database comparison')
    right.axhline(1,color='black',ls='--',lw=.8)
    right.set(xlabel='Fraction assigned to freshwater',ylabel='Ratio to central phosphorus SOS',title='b   Receiving-water sensitivity')
    left.legend(fontsize=6,loc='lower right')
    right.legend(ncol=2,fontsize=6,loc='upper left')
    for a in [left,right]:
        a.spines[['top','right']].set_visible(False)
        a.tick_params(labelsize=7)
    fig.suptitle('Diagnostic results only — source formulas are inconsistent',fontsize=8)
    fig.tight_layout(rect=[0,0,1,.95])
    fig.savefig(out/'Supplementary_Figure_7.pdf')
    plt.close(fig)

def render(out):
    for number,method in [(1,table1),(2,table2),(3,table3),(10,table10)]:
        method().to_csv(out/f'Supplementary_Table_{number}.csv',index=False)
    plot_s7(out)

def notes(out):
    # T1, cross-year age contrasts and the robustness of the 2019 ordering.
    scores=pd.read_csv(DATA/'annual_scores.csv')
    nbs=scores.pivot(index=['year','sex'],columns='age',values='NBS_common22_percent')
    comparison=pd.DataFrame({'oldest_minus_youngest':nbs['70+']-nbs['20-29'],'highest_age':nbs.idxmax(axis=1)})
    assert comparison.oldest_minus_youngest.gt(0).all() and comparison.highest_age.value_counts().to_dict()=={'70+':14,'60-69':4}
    comparison.to_csv(out/'Supplementary_Table_1_age_ranking.csv')
    nu=pd.read_csv(DATA/'nbs_sensitivity_2019.csv')
    plain=nu.intake/nu.reference
    ratio=plain*nu.energy_reference/nu.energy_intake
    case={'With vitamin A':(ratio,nu.index),'Without energy adjustment':(plain,nu.index[nu.nutrient.ne('Vitamin A')])}
    for k in nu.nutrient.unique():
        if k!='Vitamin A':
            case['Omit '+k]=(ratio,nu.index[~nu.nutrient.isin(['Vitamin A',k])])
    results=[]
    for key,(values,idx) in case.items():
        cells=nu.loc[idx,['sex','age']].assign(score=values.loc[idx].clip(upper=1)*100)
        means=cells.groupby(['sex','age']).score.mean().unstack('age')
        for sex,row in means.iterrows():
            results.append([key,sex,row['70+']-row['20-29']])
    sensitivity=pd.DataFrame(results,columns=['case','sex','oldest_minus_youngest_points'])
    assert sensitivity.oldest_minus_youngest_points.gt(0).all()
    sensitivity.to_csv(out/'Supplementary_Table_1_score_sensitivity.csv',index=False)
    # T3, alternative drink assumptions with the baseline and production data.
    drink=pd.read_csv(DATA/'beverage_sensitivity.csv')
    change=(drink.GHG/drink.loc[drink.Case.eq('main_FIES_RPS'),'GHG'].iloc[0]-1)*100
    np.testing.assert_allclose(drink.GHG_change_pct,change,atol=.08)
    drink.to_csv(out/'Supplementary_Table_3_beverage_sensitivity.csv',index=False)
    # T10 note concerns fertilizer applied to soil, separate from the corrected water emission inventory.
    fert=pd.read_csv(DATA/'fertilizer_sensitivity.csv')
    budget=pd.read_csv(DATA/'central_budgets.csv').query("indicator=='mineral_p'").set_index('source').value
    fert=fert.assign(exceeds_EAT=fert.P_g_person_day>budget.at['EAT–Lancet (2019)'],
                     exceeds_Springmann=fert.P_g_person_day>budget.at['Springmann et al. (2018)'])
    pt=fert.groupby('Case').agg(mean_g_P=('P_g_person_day','mean'),EAT_count=('exceeds_EAT','sum'),Springmann_count=('exceeds_Springmann','sum'))
    pt.to_csv(out/'Supplementary_Table_10_fertilizer_sensitivity.csv')
    assert round(pt.at['identified_feed_plus_forage_proxy','mean_g_P'],2)==8.15 and pt.at['soy_origins_only','Springmann_count']==10
