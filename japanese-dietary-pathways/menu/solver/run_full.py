"""Solve all one-day, week, benchmark, diagnostic and tolerance models with local factors."""
import os
from pathlib import Path
import subprocess
import sys

def main():
    root = Path(__file__).resolve().parent
    env = dict(os.environ)
    factor_file = env.get('MENU_FACTORS')
    if not factor_file or not Path(factor_file).is_file():
        raise SystemExit('Set MENU_FACTORS to the licensed 98-food CSV first. See the menu README.')
    output = Path(env.get('MENU_OUT', root.parent / 'output/solver')).resolve()
    if output.exists() and any(output.iterdir()):
        raise SystemExit('MENU_OUT already contains files. Choose an empty directory for this run.')
    output.mkdir(parents=True, exist_ok=True)
    env.update(MENU_OUT=str(output), MENU_FACTORS=str(Path(factor_file).resolve()), PYTHONDONTWRITEBYTECODE='1')
    def run(name, *args, **overrides):
        subprocess.run([sys.executable,str(root / name),*map(str,args)], env=dict(env,**overrides),check=True)
    run('menus_v2.py','all')
    run('build_cells.py','day')
    run('menus_week.py',output / 'week_todo.csv', WEEKOUT='week')
    run('build_cells.py','week')
    run('menus_week.py',root.parent / 'results/week_todo_2019.csv', WEEKOUT='week2019')
    run('week_diagnose.py')
    run('tolerance_sensitivity.py','0.5','2')

if __name__ == '__main__':
    main()
