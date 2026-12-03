from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
from openpyxl import load_workbook
from settings import WORK, PUBLIC, idea_root, idea35_file
R=WORK/'diagnostic'
from food_product_mapping import components

frac=pd.read_csv(PUBLIC/'diagnostic_energy.csv').set_index('FoodID').at[91,'Energy']/.45
needed={x[0] for f in range(1,99) for x in components(f,frac)[2]}
records={}
cache=R/'phosphorus_inventory_cache_private.json'
if cache.exists() and "--refresh" not in sys.argv:
 records=json.loads(cache.read_text())
else:
 for ver,path,sn in [('34',idea_root()/'AIST-IDEA_v3.4_EnglishVersion.xlsx','LCI_data'),('35',idea35_file(),'LCIデータ')]:
  w=load_workbook(path,read_only=True,data_only=True);it=w[sn].iter_rows(values_only=True)
  head=[next(it) for _ in range(4)];ci=list(head[1]).index('004116');found={}
  for row in it:
   if row[0] in needed or str(row[0]).startswith(('0111','0981')):
    found[row[0]]={'name':row[1],'unit':row[5],'reference':row[4],'P':float(row[ci])/float(row[4])}
  if ver=='35':
   for row in w['LCIA結果_EF31'].iter_rows(min_row=6,values_only=True):
    if row[0] in found:found[row[0]]['EF']=float(row[15])/float(row[4])
  records[ver]=found;w.close()
 cache.write_text(json.dumps(records,ensure_ascii=False))
w=load_workbook(idea35_file(),read_only=True,data_only=True)
cf=[(r[0],r[1],r[13]) for r in w['LCIA係数_EF31'].iter_rows(min_row=6,values_only=True) if isinstance(r[13],(int,float)) and r[13]!=0]
for row in w['LCIA結果_EF31'].iter_rows(min_row=6,values_only=True):
 if row[0]=='011411000mGLO':
  records['35']['011411000pJPN']={'name':row[1], 'unit':row[5], 'reference':row[4], 'P':float(row[15])/float(row[4]), 'EF':float(row[15])/float(row[4])}
w.close()
assert needed<=records['34'].keys() and needed<=records['35'].keys()
prod=[]
for code in sorted(records['34'].keys() & records['35'].keys()):
 a,b=records['34'][code],records['35'][code];prod.append({'Code':code,'Name34':a['name'],'Name35':b['name'],'Unit34':a['unit'],'Unit35':b['unit'],'P34':a['P'],'P35':b['P'],'EF35':b['EF'],'ratio35_34':b['EF']/a['P'] if a['P'] else np.nan})
p=pd.DataFrame(prod);p.to_csv(R/'phosphorus_ef31_products_private.csv',index=False)
assert np.allclose(p.loc[p.Code!='011411000pJPN','P35'],p.loc[p.Code!='011411000pJPN','EF35'],rtol=1e-10,atol=1e-14)
coeff=[]
for fid in range(1,99):
 v=0;held=0
 for code,unit,c,lo,hi in components(fid,frac)[2]:
  a,b=records['34'][code],records['35'][code]
  assert (a['unit']==b['unit']) or (str(a['unit']).startswith('kg') and str(b['unit']).startswith('kg')),(code,a,b)
  v+=b['EF']*c/1000
  held+=(a['P'] if code=='011411000pJPN' else b['EF'])*c/1000
 coeff.append({'FoodID':fid,'EF35_per_g':v,'EF35_held_per_g':held})
f=pd.read_csv(PUBLIC/'diagnostic_diets.csv').merge(pd.DataFrame(coeff),on='FoodID',validate='many_to_one');f['EF35']=f.Consumption_g*f.EF35_per_g
f[['Scenario','Gender','Group','FoodID','Food_orig','Consumption_g','EF35']].to_csv(R/'phosphorus_ef31_contributions_private.csv',index=False)
f['EF35_held']=f.Consumption_g*f.EF35_held_per_g
s=f.groupby(['Scenario','Gender','Group'],as_index=False)[['EF35','EF35_held']].sum();s=s.merge(pd.read_csv(R/'phosphorus_sos_by_group.csv')[['Scenario','Gender','Group','P']],on=['Scenario','Gender','Group'],validate='one_to_one');s['ratio35']=s.EF35/.0016;s['ratio34']=s.P/.0016;s['change_percent']=(s.EF35/s.P-1)*100;s.to_csv(R/'phosphorus_ef31_crosscheck.csv',index=False)
s.groupby('Scenario').mean(numeric_only=True).to_csv(R/'phosphorus_ef31_summary.csv')
b=f[f.Scenario=='Original'].groupby(['FoodID','Food_orig'],as_index=False)[['Consumption_g','EF35']].mean();old=pd.read_csv(R/'phosphorus_food_contributions_private.csv');old=old[old.Scenario=='Original'].groupby('FoodID',as_index=False).P.mean();b=b.merge(old,on='FoodID');b.to_csv(R/'phosphorus_ef31_food_summary.csv',index=False)
print(s.groupby('Scenario').mean(numeric_only=True).to_string());print(p[p.Code.str.startswith(('096111','0981','0111'))].to_string(index=False));print(b[b.FoodID.isin([1,78])].to_string(index=False))
(R/'phosphorus_ef31_verification.json').write_text(json.dumps({'products_required':len(needed),'food_groups':98,'profiles':len(s),'nonzero_EF31_flows':cf,'EF35_equals_P35_for_direct_matches':True,'direct_product_matches':89,'corn_substitution':'011411000pJPN replaced with 011411000mGLO for full EF35 sensitivity; held-old-corn alternative also reported','aggregation':'unweighted mean of 12 age-sex profiles','interpretation':'database and arithmetic crosscheck, not independent validation of freshwater discharge'},indent=2,ensure_ascii=False))
