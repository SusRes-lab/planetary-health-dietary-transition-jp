"""Check regenerated CSVs against the source tables released with the paper."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent

def compare(a,b):
    left=pd.read_csv(a,dtype=str,keep_default_na=False,encoding='utf-8-sig')
    right=pd.read_csv(b,dtype=str,keep_default_na=False,encoding='utf-8-sig')
    if not left.columns.equals(right.columns) or left.shape!=right.shape:
        raise ValueError(f'{a.name}: different rows or columns')
    for col in left:
        different=left[col].ne(right[col])
        if different.any():
            x=pd.to_numeric(left.loc[different,col],errors='coerce')
            y=pd.to_numeric(right.loc[different,col],errors='coerce')
            if x.isna().any() or y.isna().any() or not np.allclose(x,y,rtol=1e-9,atol=1e-8):
                raise ValueError(f'{a.name}: different cell in {col}')
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,default=Path('output'))
    out=parser.parse_args().out
    count=0
    for name in ('baseline','scenario','menu'):
        sources=sorted((ROOT/name/'source_data').glob('*.csv'))
        if not sources:raise ValueError(f'{name}: no archived source tables')
        for file in sources:
            compare(file,out/name/file.name);count+=1
    print(f'{count} regenerated CSV files match the release at the documented precision.')
if __name__=='__main__':
    main()
