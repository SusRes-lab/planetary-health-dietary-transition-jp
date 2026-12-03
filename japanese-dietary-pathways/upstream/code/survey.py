"""Extract published adult group means from the first (standard ages) NHNS worksheet."""
from pathlib import Path
import re
import unicodedata
import numpy as np
import pandas as pd
from openpyxl import load_workbook

NUTRIENTS = {
    'エネルギー': 'Energy', 'たんぱく質': 'Protein', '食物繊維': 'Dietary fiber',
    'ビタミンA': 'Vitamin A', 'ビタミンD': 'Vitamin D', 'ビタミンE': 'Vitamin E',
    'ビタミンK': 'Vitamin K', 'ビタミンB1': 'Thiamin', 'ビタミンB2': 'Riboflavin',
    'ナイアシン': 'Niacin equivalents', 'ナイアシン当量': 'Niacin equivalents',
    'ビタミンB6': 'Vitamin B6', 'ビタミンB12': 'Vitamin B12', '葉酸': 'Folate',
    'パントテン酸': 'Pantothenic acid', 'ビタミンC': 'Vitamin C', 'カリウム': 'Potassium',
    'カルシウム': 'Calcium', 'マグネシウム': 'Magnesium', 'リン': 'Phosphorus',
    '鉄': 'Iron', '亜鉛': 'Zinc', '銅': 'Copper', 'n-3系脂肪酸': 'n-3 fatty acids',
    'n-6系脂肪酸': 'n-6 fatty acids', '脂質': 'Total fat', '飽和脂肪酸': 'Saturated fat',
    'コレステロール': 'Cholesterol', 'ナトリウム': 'Sodium'
}
AGES = ['20-29','30-39','40-49','50-59','60-69','70+']

def label(x):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(x))).replace('、', ',').replace('〜','-').replace('~','-')

def groups(rows):
    header = next(i for i,row in enumerate(rows[:12]) if any(label(v)=='20-29歳' for v in row))
    cols = {}
    for j,value in enumerate(rows[header]):
        age = label(value).replace('歳以上','+').removesuffix('歳')
        if age in AGES or age in ('70-79','80+'):
            cols.setdefault('70+' if age in ('70-79','80+') else age, []).append(j)
    assert set(cols)==set(AGES)
    counts=rows[header+2]
    return {age:(idx, (np.ones(1) if len(idx)==1 else np.array([float(counts[j]) for j in idx]))) for age,idx in cols.items()}

def extract(source, mapping):
    foods, nutrients, colors = [], [], []
    for year in range(2011, 2020):
        for sex, suffix in [('Female','3-f'),('Male','2-m')]:
            for tab in (1, 5):
                fn=source/f'{year}-{tab}-{suffix}.xlsx'
                wb=load_workbook(fn,read_only=True,data_only=True)
                rows=list(wb.worksheets[0].values); wb.close()
                by_age=groups(rows)
                names={}
                for r in rows:
                    key=label(r[0])
                    names.setdefault(key,r)
                for age,(cols,weights) in by_age.items():
                    def mean(row):
                        values=[float(row[c]) for c in cols]
                        return np.average(values,weights=weights)
                    if tab==1:
                        for jp,name in NUTRIENTS.items():
                            if jp in names:
                                row=names[jp]
                                nutrients.append((year,sex,age,name,jp,mean(row)))
                    else:
                        unique={}
                        for row in rows:
                            fid=label(row[1]).removesuffix('.0')
                            if fid.isdigit() and 1<=int(fid)<=98:
                                unique.setdefault(int(fid),row)
                        if len(unique)!=98:raise ValueError((fn,sorted(set(range(1,99))-set(unique))))
                        for fid,row in unique.items():
                            foods.append((year,sex,age,fid,label(row[0]),mean(row)))
                        for v in mapping.itertuples():
                            value=sum(mean(names[label(jp)]) for jp in v.nhns_labels.split(' + '))
                            colors.append((year,sex,age,v.component,value))
    keys=['year','sex','age']
    return (pd.DataFrame(foods,columns=keys+['id','NHNS_label','grams_per_day']),
            pd.DataFrame(nutrients,columns=keys+['nutrient','NHNS_label','intake']),
            pd.DataFrame(colors,columns=keys+['component','grams_per_day']))
