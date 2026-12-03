"""Rebuild the nine years of nutrient scores and plotted nutrient contrasts from NHNS and DRI tables."""
from pathlib import Path
import argparse
import sys
import numpy as np
import pandas as pd
from openpyxl import load_workbook

HERE=Path(__file__).resolve().parent
REPO=HERE.parent
sys.path.insert(0,str(REPO/'upstream/code'))
from survey import AGES, extract, label

def old_age_weights(source,year,sex):
    suffix='3-f' if sex=='Female' else '2-m'
    workbook=load_workbook(source/f'{year}-1-{suffix}.xlsx',read_only=True,data_only=True)
    rows=list(workbook.worksheets[0].values)
    workbook.close()
    header=next(i for i,row in enumerate(rows[:12]) if any(label(v)=='20-29歳' for v in row))
    count_row=rows[header+2]
    counts={label(k):next((v for v in count_row[i:i+3] if isinstance(v,(int,float))),None)
            for i,k in enumerate(rows[header]) if k is not None}
    n70=counts.get('70歳以上')
    if n70 is None:
        n70=counts['70-79歳']+counts['80歳以上']
    n75=counts['(再掲)75歳以上']
    n7074=n70-n75
    if '(再掲)65-74歳' in counts:
        n6569=counts['(再掲)65-74歳']-n7074
        w6569=n6569/counts['60-69歳']
    else:
        w6569=.5
    return w6569,n75/n70

def calculate(out):
    source=REPO/'upstream/data/official/nhns'
    base=REPO/'baseline/data'
    _,raw,_=extract(source,pd.read_csv(base/'three_color_mapping.csv'))
    dri=pd.read_csv(HERE/'dri_2025.csv')
    pieces=[]
    weights=[]
    for year in range(2011,2020):
        for sex in ['Female','Male']:
            w65,w75=old_age_weights(source,year,sex)
            weights.append((year,sex,w65,w75))
            thresholds=dri[dri.sex.eq(sex)].pivot(index='nutrient',columns='DRI_age',values='reference')
            groups={'20-29':thresholds['18-29'],'30-39':thresholds['30-49'],'40-49':thresholds['30-49'],
                    '50-59':thresholds['50-64'],'60-69':(1-w65)*thresholds['50-64']+w65*thresholds['65-74'],
                    '70+':(1-w75)*thresholds['65-74']+w75*thresholds['75+']}
            for age,values in groups.items():
                series=values.copy()
                energy=series.Energy
                series['Total fat']=energy*.30/9
                series['Saturated fat']=energy*.07/9
                series['Sodium']=(6.5 if sex=='Female' else 7.5)*1000/2.54
                series['Cholesterol']=300
                ff=series.rename('reference').reset_index().assign(year=year,sex=sex,age=age,energy_reference=energy)
                pieces.append(ff)
    pd.DataFrame(weights,columns=['year','sex','fraction_65_69_within_60_69','fraction_75plus_within_70plus']).to_csv(out/'older_group_weights.csv',index=False)
    keys=['year','sex','age']
    refs=pd.concat(pieces)
    merged=refs.merge(raw,on=['nutrient']+keys,validate='one_to_one')
    energy=merged[merged.nutrient.eq('Energy')].set_index(keys).intake.rename('energy_intake')
    merged=merged.join(energy,on=keys)
    merged['ratio']=merged.intake/merged.reference*merged.energy_reference/merged.energy_intake
    is_energy=merged.nutrient.eq('Energy')
    merged.loc[is_energy,'ratio']=merged.loc[is_energy].eval('intake/reference')
    disq=['Total fat','Saturated fat','Sodium','Cholesterol']
    qual=merged.loc[~merged.nutrient.isin(['Energy']+disq)].copy()
    counts=qual.groupby(keys).size()
    assert counts.eq(22).all() and len(counts)==108
    qual['capped_percent']=100*qual.ratio.clip(upper=1)
    scores=qual.groupby(keys).agg(QI_common22=('ratio','mean'),NBS_common22_percent=('capped_percent','mean'))
    factors=merged.pivot(index=keys,columns='nutrient',values='ratio')
    scores['DI']=factors[disq].mean(axis=1)
    scores['energy_adequacy']=merged[merged.nutrient.eq('Energy')].set_index(keys).eval('intake/reference')
    scores['fat_DI']=factors['Total fat']
    scores['sodium_DI']=factors['Sodium']
    actual=pd.read_csv(base/'annual_scores.csv').set_index(keys).sort_index()
    scores=scores.sort_index()
    scores.to_csv(out/'annual_scores.csv')
    merged.to_csv(out/'nutrient_ratios.csv',index=False)
    for var in actual.columns:
        np.testing.assert_allclose(scores[var],actual[var],rtol=1e-10,atol=1e-10,err_msg=var)
    # Energy adequacy is raw intake divided by the group's reference. All other points are nutrient-density ratios.
    summaries=[]
    for name,group,mask,items in [('Young','Young',merged.age.isin(AGES[:2]),['Energy','Dietary fiber','Calcium','Magnesium','Vitamin C','Vitamin D']),
                                  ('Young','Others',~merged.age.isin(AGES[:2]),['Energy','Dietary fiber','Calcium','Magnesium','Vitamin C','Vitamin D']),
                                  ('Elderly','Elderly',merged.age.isin(AGES[4:]),['Sodium']),
                                  ('Elderly','Others',~merged.age.isin(AGES[4:]),['Sodium'])]:
        z=merged[mask&merged.nutrient.isin(items)].groupby('nutrient').ratio.agg(['mean','std','size']).reset_index()
        summaries.append(z.assign(contrast=name,group=group))
    c=pd.concat(summaries).rename(columns={'std':'sd','size':'n_stratum_year'}).set_index(['nutrient','contrast','group']).sort_index()
    c.to_csv(out/'nutrient_contrasts.csv')
    targets=pd.read_csv(base/'nutrient_contrasts.csv').set_index(['nutrient','contrast','group']).sort_index()
    np.testing.assert_allclose(c,targets[c.columns],atol=1e-10,rtol=1e-10)
    print('Checked six indices in 108 group-year profiles and 14 nutrient contrasts against the plotted source data.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    out=parser.parse_args().output
    out.mkdir(parents=True,exist_ok=True)
    calculate(out)
