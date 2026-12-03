from settings import MATRIX, idea_root
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
import json,re
B=idea_root();O=MATRIX;ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'};tag='{'+ns['s']+'}'
with ZipFile(B/'AIST-IDEA_v3.4_EnglishVersion.xlsx') as z:
 s=[''.join(x.itertext()) for x in E.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',ns)]
 wb=E.fromstring(z.read('xl/workbook.xml'));print([(x.get('name'),x.get('sheetId')) for x in wb.find('s:sheets',ns)])
 # Resolve LCI sheet via relationships.
 rel={x.get('Id'):x.get('Target') for x in E.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
 sh=next(x for x in wb.find('s:sheets',ns) if x.get('name')=='LCI_data');part=rel[sh.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')];part=part.lstrip('/') if part.startswith('/') else 'xl/'+part
 out={};pc=None
 def value(c):
  v=c.find(tag+'v')
  if v is None:return None
  return s[int(v.text)] if c.get('t')=='s' else float(v.text)
 with z.open(part) as f:
  for _,row in E.iterparse(f,events=('end',),tag=tag+'row'):
   rn=int(row.get('r'));vals={re.sub('[0-9]','',c.get('r')):value(c) for c in row}
   if rn==2:pc=next(k for k,v in vals.items() if v=='004116')
   if rn>4 and vals.get('A'):out[vals['A']]={'name':vals.get('B'),'ref':vals.get('E'),'unit':vals.get('F'),'P':vals.get(pc)}
   row.clear()
 (O/'catalog34_private.json').write_text(json.dumps(out,ensure_ascii=False));print('CATALOG',len(out),pc)
