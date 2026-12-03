"""Assemble a private four-column solve input from licensed footprint calculations."""
import argparse
import pandas as pd
import numpy as np

def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('site', help='Food-group LCIA results by Case, Region and FoodID')
    args.add_argument('phosphorus', help='Origin-adjusted phosphorus by FoodID')
    args.add_argument('output', help='Private output CSV; keep outside the public release')
    args.add_argument('--scenario-output', help='Optional private output CSV using the scenario-model column names')
    opts = args.parse_args()
    site = pd.read_csv(opts.site).query("Case == 'central' and Region == 'JPN'").set_index('FoodID')
    phos = pd.read_csv(opts.phosphorus).set_index('FoodID')
    ids = range(1,99)
    out = site.loc[ids,['GWP100_LULUCF','land_crop','blue_water']].rename(
        columns={'GWP100_LULUCF':'GHG','land_crop':'Land','blue_water':'Water'})
    out['P_origin'] = phos.loc[ids, 'identified_feed']
    if len(out) != 98 or out.index.has_duplicates or not np.isfinite(out.to_numpy()).all():
        raise ValueError('Expected one finite row per food category.')
    out.to_csv(opts.output, index_label='food_id')
    if opts.scenario_output:
        scenario = out.rename(columns={'GHG':'GHG_kg','Land':'cropland_m2yr','Water':'bluewater_m3','P_origin':'P_g'})
        scenario.to_csv(opts.scenario_output, index_label='id')

if __name__ == '__main__':
    main()
