"""Exercise the published menu models on two small cases."""
import os
from time import monotonic
import menus_v2 as day
import menus_week as week

def case(pathway, sex, age):
    c = day.CASE
    return int(c.index[(c.scenario == pathway) & (c.sex == sex) & (c.age == age)].item())

def run():
    started = monotonic()
    vgn = case('VGN', '女', '20-29')
    result, _ = week.solve_week(vgn, 'basket', None, useN=False, useE=False, tl=30)
    assert result['status'] == 'infeasible', result
    print('Women 20–29, VGN, seven days, food-group targets only:', result['status'])
    if os.environ.get('MENU_FACTORS'):
        result, _ = week.solve_week(vgn, 'basket', None, tl=30)
        assert result['status'] == 'infeasible', result
        print('Women 20–29, VGN, seven days, all constraints:', result['status'])
        psc = case('PSC', '女', '70+')
        result = day.solve(psc, 'basket', None, 'feasNE', tl=180)
        if result['status'] not in ('optimal', 'time_limit'):
            raise RuntimeError(f"Expected a feasible PSC one-day witness. Solver returned {result['status']}.")
        assert result['NBS'] >= result['NBS2019'] - 1e-6
        assert max(result[k + '_pct'] for k in day.ENVN) <= 1e-6
        print('Women ≥70, PSC, one day, all constraints:', result['status'])
    print(f'Elapsed seconds: {monotonic() - started:.1f}')

if __name__ == '__main__':
    run()
