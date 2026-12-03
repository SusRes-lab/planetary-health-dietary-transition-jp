"""Compare Data S1 with the source CSVs, cell by cell."""
import argparse, csv, math
from pathlib import Path
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parent

def cells_match(expected,actual):
    if actual is None: return expected==''
    if isinstance(actual,(float,int)):
        try:return math.isclose(float(expected),actual,abs_tol=1e-12,rel_tol=1e-13)
        except ValueError:return False
    return expected==actual

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('workbook',type=Path)
    path=parser.parse_args().workbook
    w=load_workbook(path,read_only=True,data_only=True)
    with (ROOT/'FIGURE_TABLE_INDEX.csv').open(encoding='utf-8-sig') as f:
        index=[row for row in csv.DictReader(f) if row['Supplementary_Data_1_sheet']]
    if w.sheetnames!=['Index']+[row['Supplementary_Data_1_sheet'] for row in index]:raise ValueError('Workbook index differs')
    total=0
    for item in index:
        name=item['Supplementary_Data_1_sheet'];paths=item['Source_data_in_package'].split('; ')
        rows=[];headers=None
        for p in paths:
            with (ROOT/p).open(encoding='utf-8-sig',newline='') as f:
                reader=csv.reader(f);header=next(reader)
                if headers is not None and header!=headers:raise ValueError('Header mismatch in '+p)
                headers=header;rows.extend(reader)
        actual=list(w[name].iter_rows(min_row=4,max_col=len(headers),values_only=True))
        expected=[headers,*rows]
        if len(actual)!=len(expected):raise ValueError(f'{name}: different row counts')
        for i,(wanted,observed) in enumerate(zip(expected,actual),4):
            for j,(a,b) in enumerate(zip(wanted,observed),1):
                if not cells_match(a,b):raise ValueError(f'{name}: mismatch at row {i}, column {j}: {a!r}, {b!r}')
                total+=1
    print(f'Verified {total:,} cells in {len(index)} source-data sheets against release CSVs.')
if __name__=='__main__':
    main()
