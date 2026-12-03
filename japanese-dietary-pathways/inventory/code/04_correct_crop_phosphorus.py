from settings import MATRIX, idea_root
from pathlib import Path
import json,re
import numpy as np,pandas as pd
from scipy.sparse import load_npz
O=MATRIX;g=json.loads((O/'unit_graph_private.json').read_text());cat=json.loads((O/'catalog34_private.json').read_text());codes=json.loads((O/'matrix_codes_private.json').read_text());ix={c:i for i,c in enumerate(codes)};A=load_npz(O/'upstream_matrix_private.npz');d=np.load(O/'direct_P_private.npy');raw=np.array([cat[c]['P']/cat[c]['ref'] for c in codes]);dc=d.copy();audit=[]
for k in codes:
 for r in g.get(k,{}).get('direct',[]):
  t=' '.join(str(x) for x in r[7:]);a=re.search(r'planted area\s*\(\s*([\d.Ee+-]+)\s*\[kg',t);ar=re.search(r'([\d.Ee+-]+)\s*\[m2',t)
  status='unchanged';rate=area=ratio=None
  if k.startswith(('01',)) and a and ar:
   rate=float(a[1]);area=float(ar[1]);expected=rate*area/10000;ratio=r[5]/expected if expected else None
   if rate in [1,3.9,5.7] and cat[k]['unit']=='kg' and ratio and 8<ratio<12:
    dc[ix[k]]-=.9*r[5]/cat[k]['ref'];status='literature-supported hectare conversion correction preserving original yield precision'
  if k[:9] in ['011219000','011319000','011419000','011519000','012119000','012219000','012319000'] and 'weighted averaging' in t:
   dc[ix[k]]-=.9*r[5]/cat[k]['ref'];status='same conversion correction inherited by production-weighted crop aggregate'
  if k.startswith('01') and 'sugar beet' in t and not (a and ar):
   dc[ix[k]]-=.9*r[5]/cat[k]['ref'];status='same correction inherited from explicitly documented sugar-beet proxy'
  if k.startswith('01'):audit.append(dict(Code=k,Name=cat[k]['name'],Stored_direct_P=r[5],Rate=rate,Area_written=area,Stored_to_written_formula=ratio,Corrected_direct_P=dc[ix[k]],Decision=status,Source=('Haruta 2015 Table 6' if rate==5.7 else 'JSWE 2012 p18 Fig7') if rate in [1,3.9,5.7] else 'IDEA unit-process source description'))
def solve(rhs):
 x=rhs.copy()
 for n in range(5000):
  y=rhs+A@x
  err=max(abs(y-x));x=y
  if err<1e-13:break
 assert n<4999,(n,err)
 return x,n,err
recon,n0,e0=solve(d);delta,n,e=solve(dc-d);corrected=raw+delta
assert min(corrected)>-1e-9,min(corrected)
out=pd.DataFrame({'Code':codes,'Name':[cat[k]['name'] for k in codes],'Unit':[cat[k]['unit'] for k in codes],'Original':raw,'Reconstructed_original':recon,'Correction':delta,'Corrected':corrected,'Reconstruction_relative_error':(recon-raw)/np.maximum(abs(raw),1e-12)})
out.to_csv(O/'corrected_product_coefficients_private.csv',index=False);pd.DataFrame(audit).to_csv(O/'crop_correction_register_private.csv',index=False)
json.dump({'iterations':n,'convergence':e,'corrected_direct_processes':int(sum(abs(dc-d)>0)),'residual_policy':'retain database background residual unchanged; propagate verified direct-emission changes through recovered input matrix','global_original_reconstruction_max_abs_error':float(max(abs(recon-raw)))},open(O/'upstream_checks.json','w'),indent=2)
print('corrected',sum(abs(dc-d)>0),'iterations',n,'min',min(corrected));print(out[out.Code.isin(['011111000pJPN','011311000pJPN','096111000pJPN','098100000mJPN','091111200pJPN'])].to_string(index=False));print(pd.DataFrame(audit).groupby('Decision').size())
