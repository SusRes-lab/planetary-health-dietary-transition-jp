"""Resolve local licensed sources and keep all recalculated inventories outside the release."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public_inputs'

def local_path(name):
    value = os.getenv(name)
    if not value:
        raise ValueError(f'{name} is required for this inventory calculation. See inventory/README.md.')
    return Path(value).expanduser().resolve()

WORK = local_path('INVENTORY_WORK')
if WORK == ROOT.parent or ROOT.parent in WORK.parents:
    raise ValueError('Choose INVENTORY_WORK outside the public reproduction package.')
MATRIX = WORK / 'matrix'
for folder in (MATRIX, WORK/'private', WORK/'results', WORK/'diagnostic'):
    folder.mkdir(exist_ok=True, parents=True)

def idea_root():
    return local_path('IDEA34_ROOT')

def idea35_file():
    return local_path('IDEA35_FILE')

def eco_inputs():
    return local_path('ECO312_EXPORTS')
