"""Extract the study's qualifying nutrient thresholds from the MHLW 2025 DRI notice."""
import argparse
import csv
import re
import unicodedata
from pathlib import Path
from lxml import html

SOURCE = 'https://www.mhlw.go.jp/web/t_doc?dataId=78ab4652&dataType=0'
# Table (in notice order), one-based column after the age label (men/women).
# For iron, the study uses the menstruating female RDA at 18–49.
TABLES = {
    'Energy': (1,2,5), 'Protein': (2,2,6), 'Dietary fiber': (6,1,2),
    'Vitamin D': (8,1,3), 'Vitamin E': (9,1,3), 'Vitamin K': (10,1,2),
    'Thiamin': (11,2,5), 'Riboflavin': (12,2,5), 'Niacin equivalents': (13,2,6),
    'Vitamin B6': (14,2,6), 'Vitamin B12': (15,1,2), 'Folate': (16,2,6),
    'Pantothenic acid': (17,1,2), 'Vitamin C': (19,2,5), 'Potassium': (20,1,3),
    'Calcium': (21,2,6), 'Magnesium': (22,2,6), 'Phosphorus': (23,1,3),
    'Iron': (24,2,6), 'Zinc': (25,2,6), 'Copper': (26,2,6),
    'n-3 fatty acids': (4,1,2), 'n-6 fatty acids': (3,1,2)}
GROUPS={'18~29':'18-29','30~49':'30-49','50~64':'50-64','65~74':'65-74','75以上':'75+'}

def extract(source):
    page=html.fromstring(source)
    rows=[]
    for name,(tbl,mc,fc) in TABLES.items():
        count=0
        for row in page.xpath('//table')[tbl].xpath('.//tr'):
            cells=[unicodedata.normalize('NFKC',c.text_content()).strip() for c in row.xpath('./td|./th')]
            key=next((age for raw,age in GROUPS.items() if cells and cells[0].startswith(raw)),None)
            if key:
                if name=='Iron' and key in ['18-29','30-49']:
                    fc=8
                elif name=='Iron':
                    fc=6
                for sex,col in [('Male',mc),('Female',fc)]:
                    text=cells[col]
                    value=float(re.search(r'[0-9]+(?:\.[0-9]+)?',text.replace(',','')).group())
                    rows.append((name,sex,key,value))
                count+=1
        if count!=5:raise ValueError((name,count))
    return rows

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_html',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    with args.output.open('w') as file:
        w=csv.writer(file)
        w.writerow(['nutrient','sex','DRI_age','reference'])
        w.writerows(extract(args.source_html.read_bytes()))
