"""Build and verify the 406 per-serving input rows from author-coded ingredient records."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, default=ROOT/'output/recipe_inputs.npz')
    args=cli.parse_args()
    path=ROOT/'inputs/ingredients'
    records=pd.read_csv(path/'ingredient_coding.csv')
    profiles=pd.read_csv(path/'nutrition_profiles_per100g.csv').set_index('profile')
    cost_inputs=np.load(ROOT/'inputs/pathway_inputs.npz')
    nutrients=list(cost_inputs['nutrients'])
    dishes=pd.read_csv(ROOT/'inputs/dishes.csv').id
    assert len(records)==3495 and set(records.dish_id)==set(dishes)
    dish_indices=pd.Series(range(len(dishes)),index=dishes)
    ing_dishes=records.dish_id.map(dish_indices).to_numpy()
    edible_g=records.batch_g*records.edible_fraction*records.state_factor/records.portions
    nutrients_per_portion=profiles.loc[records.profile,nutrients].to_numpy()*edible_g.to_numpy()[:,None]/100
    center=np.zeros((len(dishes),len(nutrients)))
    np.add.at(center,ing_dishes,nutrients_per_portion)

    food=pd.read_csv(path/'food_assignment.csv',dtype={'dry_food_code':str})
    moisture=pd.read_csv(path/'dry_food_water.csv',dtype={'dry_food_code':str}).set_index('dry_food_code')
    multipliers=((100-moisture.dry_water_g_per100g)/(100-moisture.as_eaten_water_g_per100g))
    grams=food.edible_group_g*food.dry_food_code.map(multipliers).fillna(1)
    ix=records.set_index('row').dish_id.loc[food.row].map(dish_indices).to_numpy()
    by_food=np.zeros((len(dishes),98))
    np.add.at(by_food,(ix,food.food_id.to_numpy()-1),grams)
    dashi_g=np.zeros(len(dishes))
    selected=food.granulated_dashi.astype(bool).to_numpy()
    assert (food.food_id[selected] == 97).all()
    np.add.at(dashi_g,ix[selected],food.edible_group_g.to_numpy()[selected])
    price=cost_inputs['price']
    extra_cost=(price[:,97]-price[:,96])[:,None]*dashi_g

    rules={'carb_40g':(0,records.guide_carb_g/40),
           'side_70g':(1,records.guide_edible_g*records.side_multiplier/70),
           'protein_6g':(2,records.guide_protein_g/6),
           'calcium_100mg':(3,records.guide_calcium_mg/100),
           'fruit_100g':(4,records.guide_edible_g/100)}
    servings=np.zeros((len(dishes),5))
    assert set(records.food_guide_rule) == set(rules)|{'none'}
    for rule,(category,values) in rules.items():
        mask=records.food_guide_rule==rule
        np.add.at(servings[:,category],ing_dishes[mask],values[mask])
    outputs=dict(center=center,servings=servings,grams=by_food,extra_cost=extra_cost)
    reference=np.load(ROOT/'inputs/recipe_inputs.npz')
    for name,x in outputs.items():
        delta=np.max(np.abs(x-reference[name]))
        np.testing.assert_allclose(x,reference[name],rtol=1e-10,atol=2e-9)
        print(name,x.shape,f'maximum absolute difference {delta:.2g}')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(args.out,**outputs)

if __name__=='__main__':
    main()
