"""Run an optional licensed preprocessing stage, writing outside the release tree."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

STAGES = {
    'matrix': ['01_extract_unit_processes','02_extract_inventory','03_build_supply_chain','04_correct_crop_phosphorus'],
    'footprints': ['extract_idea','run_2019','eat_springmann_screen'],
    'origin-p': ['origin_phosphorus','panel_sources'],
    'diagnostic': ['diagnostic34','diagnostic35'],
    'solver-factors': [],
}
def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage', choices=[*STAGES,'all'])
    cli.add_argument('--work', required=True, type=Path, help='Private work directory external to the public release')
    cli.add_argument('--idea34', type=Path, help='IDEA v3.4 English workbook and manual directory')
    cli.add_argument('--idea35', type=Path, help='IDEA v3.5 Japanese workbook for diagnostic screening only')
    cli.add_argument('--eco312', type=Path, help='User-exported ecoinvent v3.12 crop exchange/provider CSV directory')
    opts=cli.parse_args()
    env=dict(os.environ, INVENTORY_WORK=str(opts.work.resolve()), PYTHONDONTWRITEBYTECODE='1')
    for k,val in [('IDEA34_ROOT',opts.idea34),('IDEA35_FILE',opts.idea35),('ECO312_EXPORTS',opts.eco312)]:
        if val: env[k]=str(val.expanduser().resolve())
    stages = list(STAGES) if opts.stage == 'all' else [opts.stage]
    for stage in stages:
        if stage == 'solver-factors':
            work = opts.work.resolve()
            release = Path(__file__).resolve().parents[1]
            if work == release or release in work.parents:
                cli.error('Choose a private work directory outside the public release.')
            source = work/'private'
            subprocess.run([sys.executable, str(release/'menu/solver/prepare_factors.py'),
                            str(source/'food_group_coefficients_private.csv'), str(source/'importP_g_per_g.csv'),
                            str(source/'menu_factors.csv'), '--scenario-output', str(source/'scenario_factors.csv')],
                           check=True, env=env)
            continue
        for name in STAGES[stage]:
            print(f'Running {stage}/{name}',flush=True)
            subprocess.run([sys.executable,str(Path(__file__).parent/'code'/f'{name}.py')],check=True,env=env)

if __name__ == '__main__':
    main()
