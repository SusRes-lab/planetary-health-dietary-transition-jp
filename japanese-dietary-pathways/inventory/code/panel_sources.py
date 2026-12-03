"""Produce private, full-precision group aggregates from the regenerated inventories."""
import pandas as pd
from settings import PUBLIC, WORK

GROUPS = {
    'Meat':range(61,70),'Seafood':range(48,61),'Eggs':[70],'Soy products':range(18,24),
    'Milk and dairy products':range(71,76),'Rice':[1,2,3],'Bread':[4,5],'Noodle':range(6,13),
    'Tuber or starchy vegetables':range(13,17),'Oil':range(76,81),'Sugar':[17],
    'Vegetables':[*range(25,39),47],'Mushrooms':[46],'Fruits':range(39,46),
    'Seasonings':range(92,99),'Snacks':range(81,86),'Beverages':[89,90,91],'Alcohol':[86,87,88],'Others':[24]}
AGES={'20-29':'Young','30-39':'Young','40-49':'Mid','50-59':'Mid','60-69':'Elderly','70+':'Elderly'}
BUDGETS = {'GHG':(0.825989211,None),
           'Land':(13e12 / 7794798739 / 365,12.6e12 / 7794798739 / 365),
           'Water':(2500e9 / 7794798739 / 365,1980e9 / 7794798739 / 365),
           'Pfert':(8e12 / 7794798739 / 365,16e12 / 7794798739 / 365)}

def main():
    dest=WORK/'panel_sources'
    dest.mkdir(exist_ok=True)
    food=pd.read_csv(WORK/'results/food_contributions_2019.csv').query("Scenario == 'Original'").copy()
    food['Gender']=food.Sex.map({'女':'Female','男':'Male'})
    food['Group']=food.Age
    food['Fine']=food.FoodID.map({i:g for g,ids in GROUPS.items() for i in ids})
    food['Age3']=food.Group.map(AGES)
    assert food.Fine.notna().all() and len(food)==98*12
    src=pd.read_csv(WORK/'private/importP_g_per_g.csv').set_index('FoodID')
    food['Pfert']=food.g*food.FoodID.map(src.IDEA_original_trace)
    food['Pfert_primary']=food.g*food.FoodID.map(src.identified_feed)
    keys=['Gender','Group']
    tab=food.groupby(keys,as_index=False)[['g','GHG','Land','Water','Pfert','Pfert_primary']].sum()
    tab['Age3']=tab.Group.map(AGES)
    for k,(base,alt) in BUDGETS.items():
        factor=tab['Pfert_primary' if k=='Pfert' else k]
        tab[k+'_ratio_ring']=factor/base
        if alt: tab[k+'_ratio_Springmann']=factor/alt
    tab.to_csv(dest/'Figure_2_panel_a_group_totals_and_ratios.csv',index=False)
    shares=[]
    for k in BUDGETS:
        s=food.pivot_table(index=keys,columns='Fine',values=k,aggfunc='sum')
        shares.append((s.div(s.sum(axis=1),axis=0)*100).assign(indicator=k).reset_index())
    pd.concat(shares).to_csv(dest/'Figure_2_panels_b-e_food_group_shares_pct.csv',index=False)
    g=food.groupby(['Age3',*keys])[['g','GHG','Pfert']].sum().groupby('Age3').mean()
    rows=[]
    for m in ('Pfert','GHG'):
        for a,b in [('Young','Mid'),('Mid','Elderly')]:
            qa,qb=g.at[a,'g'],g.at[b,'g']
            ia,ib=g.at[a,m]/qa,g.at[b,m]/qb
            q=(qb-qa)*(ia+ib)/2
            c=(ib-ia)*(qa+qb)/2
            rows.append([m,f'{a}->{b}',q,c,q+c])
    pd.DataFrame(rows,columns=['indicator','comparison','quantity_effect','composition_effect','total_difference']).to_csv(
        dest/'Figure_2_panel_f_decomposition.csv',index=False)
    pd.Series({m:v[0] for m,v in BUDGETS.items()}).to_csv(
        dest/'Figure_2_ring_references.csv',header=['ring_reference_per_person_day'])
    s10=food.groupby(keys)[['P_water_uncorrected','P']].sum().mul(1000).reset_index()
    s10['sex']=s10.Gender.map({'Female':'Women','Male':'Men'})
    s10=s10.rename(columns={'Group':'age_years','P_water_uncorrected':'original_g_P_to_unspecified_water_person_day',
                            'P':'corrected_g_P_to_unspecified_water_person_day'}).assign(NHNS_year=2019,diet='Baseline')
    s10[['age_years','sex','NHNS_year','diet','original_g_P_to_unspecified_water_person_day',
         'corrected_g_P_to_unspecified_water_person_day']].to_csv(dest/'Supplementary_Table_10.csv',index=False)

if __name__ == '__main__':
    main()
