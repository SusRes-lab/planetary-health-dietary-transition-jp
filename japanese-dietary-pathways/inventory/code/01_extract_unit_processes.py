from settings import MATRIX, idea_root
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
import json,time
B=idea_root();P=B/'AIST-IDEA_v3.4_Manual/Manual_part3_unit process dataset_Ver. 3.4_English';O=MATRIX
ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
def rows(z,part):
 strings=[]
 if 'xl/sharedStrings.xml' in z.namelist():
  strings=[''.join(x.itertext()) for x in E.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',ns)]
 root=E.fromstring(z.read(part))
 for row in root.findall('.//s:sheetData/s:row',ns):
  v=[]
  for c in row.findall('s:c',ns):
   t=c.get('t');x=c.find('s:v',ns)
   if t=='inlineStr':val=''.join(c.find('s:is',ns).itertext())
   elif x is None:continue
   elif t=='s':val=strings[int(x.text)]
   else:
    try:val=float(x.text)
    except:val=x.text
   v.append(val)
  yield v
out={};files=sorted(P.glob('P*.xlsx'))
if not files: raise FileNotFoundError(f'No IDEA unit workbooks in {P}')
for i,f in enumerate(files):
 try:
  with ZipFile(f) as z:
   rr=list(rows(z,'xl/worksheets/sheet3.xml'))
   inp=[];direct=[];products=[]
   for r in rr:
    if len(r)<7 or r[1] not in ['Intermediate flow','Elementary flow']:continue
    rec=r[:7]
    if r[1]=='Intermediate flow' and r[2]=='input':inp.append(rec)
    elif r[1]=='Elementary flow' and r[3]=='004116':direct.append(r)
    elif r[0]=='Products' and r[2]=='output':products.append(rec)
   out[f.stem[1:]]={'inputs':inp,'direct':direct,'products':products}
 except Exception as e:out[f.stem]={'error':str(e)}
 if i%2000==0:print(i,len(files),flush=True)
if any('error' in v for v in out.values()): raise ValueError('One or more IDEA unit workbooks could not be read.')
(O/'unit_graph_private.json').write_text(json.dumps(out,ensure_ascii=False));print('DONE',len(out),sum('error' in v for v in out.values()))
