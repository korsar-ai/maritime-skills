#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

UNITS_TO_L = {'l': 1.0, 'usgal': 3.785411784, 'impgal': 4.54609}


def fuel_plan(fuel: float, burn_per_h: float, speed_kt: float, unit: str = 'l', reserve_fraction: float = 1 / 3) -> dict[str, Any]:
    """Total and usable range/endurance. burn_per_h is in the same unit as fuel."""
    for k, v in (('fuel', fuel), ('burn_per_h', burn_per_h), ('speed_kt', speed_kt), ('reserve_fraction', reserve_fraction)):
        if not math.isfinite(v):
            raise ValueError(f'{k} must be finite')
    if unit not in UNITS_TO_L:
        raise ValueError(f'unit must be one of {sorted(UNITS_TO_L)}')
    if fuel < 0 or speed_kt < 0:
        raise ValueError('fuel and speed must be non-negative')
    if burn_per_h <= 0:
        raise ValueError('burn rate must be positive')
    if not 0 <= reserve_fraction < 1:
        raise ValueError('reserve fraction must be in [0, 1)')
    total_h = fuel / burn_per_h
    usable_h = total_h * (1 - reserve_fraction)
    res = {
        'fuel_litres': round(fuel * UNITS_TO_L[unit], 3),
        'endurance_total_h': round(total_h, 3),
        'endurance_usable_h': round(usable_h, 3),
        'range_total_nm': round(total_h * speed_kt, 3),
        'range_usable_nm': round(usable_h * speed_kt, 3),
        'consumption_per_nm': round(burn_per_h / speed_kt, 4) if speed_kt > 0 else None,
        'reserve_fraction': reserve_fraction,
    }
    for k, v in res.items():
        if v is not None and not math.isfinite(v):
            raise ValueError(f'result {k} is not finite; inputs out of range')
    return res


def main() -> None:
    p = argparse.ArgumentParser(description='Fuel range and endurance with a reserve (default one-third rule).')
    p.add_argument('--fuel', type=float, required=True, help='Fuel on board')
    p.add_argument('--burn-per-h', type=float, required=True, help='Burn rate per hour, same unit as --fuel')
    p.add_argument('--speed-kt', type=float, required=True)
    p.add_argument('--unit', choices=sorted(UNITS_TO_L), default='l')
    p.add_argument('--reserve-fraction', type=float, default=1 / 3)
    p.add_argument('--json', action='store_true')
    a = p.parse_args()
    try:
        res = fuel_plan(a.fuel, a.burn_per_h, a.speed_kt, a.unit, a.reserve_fraction)
    except ValueError as e:
        p.error(str(e))
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f'Total: {res["range_total_nm"]} NM / {res["endurance_total_h"]} h; usable: {res["range_usable_nm"]} NM / {res["endurance_usable_h"]} h')


if __name__ == '__main__':
    main()
