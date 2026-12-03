"""Run the public figure, table and data reconstructions from a clean directory."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=Path('output'),help='destination for rebuilt tables and figures')
    args=parser.parse_args()
    out=args.out.resolve()
    modules = [
        ('upstream/reproduce.py','--out','upstream'),
        ('upstream/rebuild_prices.py','--out','prices'),
        ('annual_reference/reproduce.py','--output','annual_reference'),
        ('baseline/reproduce.py','--output','baseline'),
        ('scenario/code/build.py','--out','scenario'),
        ('scenario/code/verify.py','--out','scenario'),
        ('menu/scripts/prepare_recipes.py','--out','menu/recipe_inputs.npz'),
        ('menu/scripts/reproduce.py','--out','menu'),
    ]
    for script, option, folder in modules:
        print(f'Running {script}',flush=True)
        subprocess.run([sys.executable,str(ROOT/script),option,str(out/folder)],cwd=ROOT,check=True)
    subprocess.run([sys.executable,str(ROOT/'menu/solver/smoke_solver.py')],cwd=ROOT,check=True)
    subprocess.run([sys.executable,str(ROOT/'verify_outputs.py'),'--out',str(out)],check=True)
    subprocess.run([sys.executable, str(ROOT / 'verify_workbook.py'),
                    str(ROOT / 'Supplementary_Data_1_source_data.xlsx')], check=True)
    subprocess.run([sys.executable, str(ROOT / 'verification/check_table_summaries.py'),
                    '--scenario', str(out / 'scenario')], check=True)
    print(f'Public rebuild complete. Results are in {out}.')
if __name__=='__main__':
    main()
