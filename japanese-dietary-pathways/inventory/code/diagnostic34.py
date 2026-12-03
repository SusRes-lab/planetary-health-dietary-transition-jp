"""Conditional total-P screening from cumulative IDEA elementary flows.

Total P is counted once. Organic P compounds and extracted P resources are
not added to total P. Unspecified water uses the IW+ default, not an observed
freshwater fraction. Raw licensed intensities remain in private output files.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from openpyxl import load_workbook
from food_product_mapping import components

from settings import WORK, PUBLIC, idea_root
R=WORK/'diagnostic'
SOURCE=idea_root() / 'AIST-IDEA_v3.4_EnglishVersion.xlsx'

def main():
    coef=pd.read_csv(PUBLIC/'diagnostic_energy.csv').set_index('FoodID')
    frac=coef.at[91,'Energy']/.45
    needed={c[0] for fid in range(1,99) for c in components(fid,frac)[2]}
    wb=load_workbook(SOURCE,read_only=True,data_only=True)
    sheet=wb['LCI_data']; it=sheet.iter_rows(values_only=True)
    headers=[next(it) for _ in range(4)]
    pc=[i for i,x in enumerate(headers[1]) if x=='004116']; assert len(pc)==1
    col=pc[0]; assert headers[2][col]=='Emissions, P total, water, unspecified' and headers[3][col]=='kg'
    inventory={}
    for row in it:
        if row[0] in needed:
            assert row[col] is not None and float(row[4])>0
            inventory[row[0]]=(row[5],float(row[col])/float(row[4]))
    wb.close(); assert needed==set(inventory),needed-set(inventory)
    rows=[]
    for fid in range(1,99):
        _,_,cs,_=components(fid,frac); v=np.zeros(3)
        for code,unit,central,low,high in cs:
            iu,p=inventory[code]
            assert iu==unit or (unit=='kg-小麦粉' and 'kg' in iu),(code,unit,iu)
            v+=p*np.array([central,low,high])/1000
        rows.append(dict(FoodID=fid,P_per_g=v[0],P_low_per_g=min(v),P_high_per_g=max(v)))
    cross=pd.DataFrame(rows);cross.to_csv(R/'phosphorus_coefficients_private.csv',index=False)
    food=pd.read_csv(PUBLIC/'diagnostic_diets.csv'); j=food.merge(cross,on='FoodID',validate='many_to_one')
    for x in ['P','P_low','P_high']:j[x]=j.Consumption_g*j[x+'_per_g']
    j[['Scenario','Gender','Group','FoodID','P','P_low','P_high']].to_csv(R/'phosphorus_food_contributions_private.csv',index=False)
    s=j.groupby(['Scenario','Gender','Group'],as_index=False)[['P','P_low','P_high']].sum()
    s['IW_PO4_equivalent']=s.P*3.06
    # Gebara Table 1 is kg P in phosphate equivalents, not kg phosphate.
    # Normalize both numerator and denominator to the P basis.
    for label,b in [('central',.0016),('strict',.0013),('lenient',.0019)]:s['ratio_'+label]=s.P/b
    assert np.allclose(s.ratio_central,s.IW_PO4_equivalent/(.0016*3.06))
    s['freshwater_fraction_to_reach_central']=.0016/s.P
    s['ratio_envelope_min']=s.P_low/.0019;s['ratio_envelope_max']=s.P_high/.0013
    s.to_csv(R/'phosphorus_sos_by_group.csv',index=False)
    summary=s.groupby('Scenario',as_index=False).mean(numeric_only=True)
    summary.to_csv(R/'phosphorus_sos_summary.csv',index=False)
    sensitivity=[]
    for fraction in [0.,.25,.5,.75,1.]:
        t=s[['Scenario','Gender','Group','P']].copy();t['Freshwater_fraction']=fraction;t['P_screen']=t.P*fraction;t['ratio_central']=t.P_screen/.0016;sensitivity.append(t)
    pd.concat(sensitivity).to_csv(R/'phosphorus_receiving_water_sensitivity.csv',index=False)
    checks=dict(food_groups=98,matched_products=len(needed),profiles=len(s),total_P_flow='004116',compartment='water, unspecified',reference_unit='kg P',IW_factor=3.06,IW_unit='kg PO4 P-lim eq',SOS_unit='kg P as phosphate equivalent/person/day',SOS=[.0013,.0016,.0019],double_count_policy='total P once; no addition of P resource extraction or organic P compounds',assessment='conditional screening using unspecified-water default; not measured freshwater discharge',scope='cradle to gate; excludes household sewage and downstream stages',all_finite=bool(np.isfinite(s.select_dtypes('number')).all().all()))
    (R/'phosphorus_sos_verification.json').write_text(json.dumps(checks,indent=2))
    print(summary[['Scenario','P','ratio_central']].to_string(index=False))
if __name__=='__main__':main()
