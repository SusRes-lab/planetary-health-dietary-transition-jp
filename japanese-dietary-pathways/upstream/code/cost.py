"""Calculate 2019 JPY per gram as eaten from retail units, yields and household losses."""
import numpy as np
import pandas as pd

def calculate(folder):
    read=lambda name: pd.read_csv(folder/(name+'.csv'))
    factor=read('factor').set_index('编号')
    loss=read('loss').set_index('编号')['可食损耗率']
    fish=read('fish').set_index('编号')['参考可食率']
    price=read('price')
    f=factor.reindex(price['编号']).reset_index()
    edible=price['编号'].map(fish).fillna(f['初始可食率'])
    kept=(1-price['编号'].map(loss)).where(price['价格来源']!='FIES支出÷NHNS摄入',1.)
    price['JPY_per_g']=price['价格']/(f['每单位量']*f['单位密度']*f['出成率']*edible*kept)
    for (food,age),g in read('brew').groupby(['编号','户主年龄']):
        share=g['冲泡份额'].iloc[0]
        brewed=(g['日元每100g干品']/100/g['冲泡得率']*g['干品内部权重']).sum()
        bottled=g['即饮日元每100mL'].iloc[0]/100
        price.loc[(price['编号']==food)&(price['户主年龄']==age),'JPY_per_g']=(share*brewed+(1-share)*bottled)/(1-loss[food])
    return price[['编号','户主年龄','JPY_per_g']].rename(columns={'编号':'id','户主年龄':'age'}).replace({'<=29':'20-29','>=70':'70+','≥70':'70+'})
