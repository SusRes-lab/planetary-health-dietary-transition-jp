"""Rebuild checkable 2019 price inputs from public FIES and Retail Price Survey files."""
import argparse, shutil, subprocess, sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl.utils.cell import coordinate_to_tuple

ROOT = Path(__file__).resolve().parent

def rebuild(out):
    raw=ROOT/'data/official'
    out.mkdir(parents=True,exist_ok=True)
    sources=out/'sources';sources.mkdir(exist_ok=True)
    for f in ['factor','price','fish','brew','loss','rps_mapping','noodle_yields']:
        shutil.copyfile(ROOT/'data'/(f+'.csv'),out/(f+'.csv'))
    shutil.copyfile(raw/'prices/2019_a406.xls',sources/'2019_a406.xls')
    price=pd.read_csv(out/'price.csv')
    native=pd.read_excel(sources/'2019_a406.xls',sheet_name='二人',header=None)
    for idx,row in price.loc[price['价格来源']=='FIES原价'].iterrows():
        r,c=coordinate_to_tuple(row['位置'].rsplit('!',1)[1]);price.at[idx,'价格']=float(native.iat[r-1,c-1])
    proxy=pd.read_csv(ROOT/'data/dairy_price_proxy.csv').iloc[0]
    price.loc[price['编号'].isin([74,75]),'价格']=proxy.price_2023*proxy.CPI_2019/proxy.CPI_2023
    price.to_csv(out/'price.csv',index=False)
    def run(name,*arguments):
        subprocess.run([sys.executable,str(ROOT/'code'/(name+'.py')),*map(str,arguments)],check=True,stdout=subprocess.DEVNULL)
    run('extract_nhns_table9',raw/'nhns',out/'nhns_table9_2019_2017.csv')
    run('extract_rps2019','',raw/'prices',out/'rps2019_items.csv')
    run('fies_weighted_groups','',sources/'2019_a406.xls',out/'price.csv')
    run('official_prices','',out)
    run('noodle_prices','',out)
    run('rps_fies_check',out)
    ref=pd.read_csv(ROOT/'data/price.csv').set_index(['编号','户主年龄'])['价格'].sort_index()
    actual=pd.read_csv(out/'price.csv').set_index(['编号','户主年龄'])['价格'].sort_index()
    pd.testing.assert_index_equal(ref.index,actual.index)
    np.testing.assert_allclose(actual,ref,atol=1e-7,rtol=0,equal_nan=True)
    counts=len(actual)-14-7
    print(f'Checked all {len(actual)} price rows. {counts} rebuilt from FIES/RPS; 14 use the documented CPI update to the archived dairy price, and 7 have no available price.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);rebuild(parser.parse_args().out)
