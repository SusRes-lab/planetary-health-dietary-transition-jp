"""Rebuild public NHNS intake, published-food-group contributions, costs and 2019 scores."""
import argparse, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'code'))
from survey import extract
from cost import calculate

def same(expected,calculated,keys,a,b,tol=1e-7):
    both=expected.merge(calculated,on=keys,how='outer',indicator=True,validate='one_to_one')
    if not both['_merge'].eq('both').all(): raise ValueError(f'Unmatched keys: {keys}')
    np.testing.assert_allclose(both[a],both[b],rtol=0,atol=tol)
    return len(both)

def main(output):
    data=ROOT/'data'
    baseline=ROOT.parent/'baseline/data'
    scenario=ROOT.parent/'scenario/inputs'
    output.mkdir(parents=True,exist_ok=True)
    mapping=pd.read_csv(baseline/'three_color_mapping.csv')
    foods,nutrients,colors=extract(data/'official/nhns',mapping)
    k=['year','sex','age']
    same(pd.read_csv(baseline/'food_intake_annual.csv'),colors,k+['component'],'mean','grams_per_day')
    foods.to_csv(output/'nhns_food_intake.csv',index=False)
    nutrients.to_csv(output/'nhns_nutrient_intake.csv',index=False)
    colors.to_csv(output/'three_color_components.csv',index=False)
    cpg=calculate(data); age_costs=cpg.query("age!='All'").copy()
    base19=foods.query('year==2019').drop(columns='year')
    qty=base19.merge(age_costs,on=['id','age'],validate='many_to_one')
    if set(qty.loc[qty.JPY_per_g.isna(),'id']) != {68}: raise ValueError('Unexpected foods with missing prices')
    # Whale meat (68) has no price. Its intake is retained, and the 97 priced groups contribute to cost.
    qty['daily_cost_JPY']=qty['grams_per_day']*qty['JPY_per_g']
    sums=qty.groupby(['sex','age'],as_index=False).daily_cost_JPY.sum()
    same(pd.read_csv(baseline/'retail_cost.csv'),sums,['sex','age'],'total_cost','daily_cost_JPY')
    same(pd.read_csv(scenario/'baseline_foods.csv').query('id<=98'),qty,['sex','age','id'],'baseline_g','grams_per_day')
    qty.to_csv(output/'baseline_food_costs.csv',index=False)
    sums.to_csv(output/'baseline_cost_by_group.csv',index=False)
    refs=pd.read_csv(data/'references_2019.csv')
    n19=nutrients.query('year==2019')
    energy=n19.query("nutrient=='Energy'")[['sex','age','intake']].rename(columns={'intake':'energy_reported'})
    fields=['sex','age']
    ratios=refs.merge(n19,on=fields+['nutrient'],validate='one_to_one').merge(energy,on=fields,validate='many_to_one')
    assert len(ratios)==324
    ratios['ratio']=(ratios.intake/ratios.reference)*(ratios.energy_reference/ratios.energy_reported)
    good=ratios.query("role=='QI' and nutrient!='Vitamin A'").copy();good['capped']=100*good.ratio.clip(upper=1)
    scores=good.groupby(fields).agg(QI=('ratio','mean'),NBS=('capped','mean')).join(ratios.query("role=='DI'").groupby(fields).ratio.mean().rename('DI_rebuilt')).reset_index()
    target=pd.read_csv(baseline/'annual_scores.csv').query('year==2019')
    for a,b in [('QI_common22','QI'),('NBS_common22_percent','NBS'),('DI','DI_rebuilt')]:same(target,scores,fields,a,b)
    ratios.to_csv(output/'nutrient_components_2019.csv',index=False);scores.to_csv(output/'scores_2019.csv',index=False)
    print(f'Checked {len(colors)} plotted annual intake components, {len(qty)} age–sex food amounts, {len(sums)} baseline costs and 36 nutrition scores against the released data.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True); main(p.parse_args().out)
