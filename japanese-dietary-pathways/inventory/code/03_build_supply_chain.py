from settings import MATRIX, idea_root
from pathlib import Path
import json,sys,re
import numpy as np,pandas as pd
from scipy.sparse import coo_matrix,eye,save_npz
from scipy.sparse.linalg import spsolve
from openpyxl import load_workbook
O=MATRIX;g=json.loads((O/'unit_graph_private.json').read_text());cat=json.loads((O/'catalog34_private.json').read_text());codes=sorted(cat);ix={k:i for i,k in enumerate(codes)}
w=load_workbook(idea_root()/'AIST-IDEA_v3.4_Manual/Manual_Appendix_Ver. 3.4/Appendix (9) Conversion factor table.xlsx',read_only=True,data_only=True)
conv={}
for r in w.worksheets[0].iter_rows(min_row=2,values_only=True):
 if isinstance(r[3],(int,float)) and r[4]:conv[(r[0],str(r[4]))]=r[3]
w.close()
def factor(code,u):
 target=cat[code]['unit']
 if u==target:return 1
 if (u,target) in [('g','kg'),('mL','L')]:return .001
 if (u,target)==('t','kg'):return 1000
 a=conv.get((code,u+'/'+target));b=conv.get((code,target+'/'+u))
 if a:return 1/a
 if b:return b
 # GLO copies are country-neutral versions; only use an identical product's conversion when available.
 a=conv.get((code[:-3]+'JPN',u+'/'+target));b=conv.get((code[:-3]+'JPN',target+'/'+u))
 if code.endswith('GLO') and a:return 1/a
 if code.endswith('GLO') and b:return b
 return None
rr=[];cc=[];vv=[];direct=np.zeros(len(codes));missing=[]
for code in codes:
 if code not in g:missing.append((code,'NO PROCESS','',''));continue
 v=g[code];ref=next((r[5] for r in v['products'] if r[3]==code),1)
 direct[ix[code]]=sum(r[5] for r in v['direct'])/ref
 for r in v['inputs']:
  target=r[3];amt=r[5]
  if not isinstance(amt,(float,int)):continue
  if target not in ix:
   missing.append((code,target,r[6],'missing product'));continue
  cf=factor(target,r[6])
  if cf is None:missing.append((code,target,r[6],cat[target]['unit']));continue
  rr.append(ix[code]);cc.append(ix[target]);vv.append(amt*cf/ref)
A=coo_matrix((vv,(rr,cc)),shape=(len(codes),len(codes))).tocsr();raw=np.array([cat[c]['P']/cat[c]['ref'] for c in codes]);res=raw-direct-A@raw
out=pd.DataFrame({'Code':codes,'Name':[cat[c]['name'] for c in codes],'P_original':raw,'Direct_P':direct,'Input_P':A@raw,'Residual':res,'relative_residual':res/np.maximum(abs(raw),1e-12)})
out.to_csv(O/'matrix_reconciliation_private.csv',index=False);pd.DataFrame(missing,columns=['Product','Input','Input_unit','Target_unit_or_reason']).to_csv(O/'matrix_unresolved_links_private.csv',index=False);save_npz(O/'upstream_matrix_private.npz',A);np.save(O/'direct_P_private.npy',direct);(O/'matrix_codes_private.json').write_text(json.dumps(codes));print('matrix',A.shape,A.nnz,'missing',len(missing));print(out[out.Code.str.startswith(('011111','011311','096111','0981'))].to_string(index=False));print('worst',out.reindex(out.Residual.abs().sort_values(ascending=False).index).head(10).to_string(index=False))
