#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

BOTTOM_FACTOR = {'sand': 1.0, 'mud': 1.05, 'clay': 1.0, 'weed': 1.35, 'rock': 1.5}


def calculate_anchorage(
    depth_m: float,
    bow_height_m: float,
    tide_rise_m: float,
    loa_m: float,
    wind_kt: float,
    rode: str = 'chain',
    bottom: str = 'sand',
    hazard_dist_m: float | None = None,
) -> dict[str, Any]:
    inputs = {'depth_m': depth_m, 'bow_height_m': bow_height_m, 'tide_rise_m': tide_rise_m, 'loa_m': loa_m,
              'wind_kt': wind_kt, 'hazard_dist_m': 0.0 if hazard_dist_m is None else hazard_dist_m}
    for name, value in inputs.items():
        if not math.isfinite(value):
            raise ValueError(f'{name} must be finite')
    if depth_m <= 0 or loa_m <= 0:
        raise ValueError('depth_m and loa_m must be positive')
    if wind_kt < 0 or (hazard_dist_m is not None and hazard_dist_m < 0):
        raise ValueError('wind_kt and hazard_dist_m must be non-negative')
    vertical_m = depth_m + max(bow_height_m, 0.0) + max(tide_rise_m, 0.0)

    # Recommended baseline scope ratio by rode type & forecast wind
    if rode == 'chain':
        base_scope = 4.0 if wind_kt < 15 else (5.0 if wind_kt < 25 else (6.0 if wind_kt < 35 else 7.0))
    else:
        base_scope = 6.0 if wind_kt < 15 else (7.0 if wind_kt < 25 else (8.0 if wind_kt < 35 else 10.0))

    factor = BOTTOM_FACTOR.get(bottom, 1.1)
    rec_scope = round(base_scope * factor, 1)
    rode_length_m = round(vertical_m * rec_scope, 1)
    # Scope is sized for high water; the same rode reaches furthest at low water.
    low_water_m = depth_m + max(bow_height_m, 0.0)
    try:
        horiz_rode_m = math.sqrt(max(rode_length_m ** 2 - low_water_m ** 2, 0.0))
    except OverflowError:
        raise ValueError('result is not finite; inputs out of range') from None
    swing_radius_m = round(horiz_rode_m + loa_m, 1)
    if not all(math.isfinite(v) for v in (vertical_m, rode_length_m, horiz_rode_m, swing_radius_m)):
        raise ValueError('result is not finite; inputs out of range')

    clearance_m = None
    status = 'SAFE'
    if bottom in ('weed', 'rock') or hazard_dist_m is None:
        status = 'CAUTION'
    if hazard_dist_m is not None:
        clearance_m = round(hazard_dist_m - swing_radius_m, 1)
        if clearance_m < 5.0:
            status = 'UNSAFE'
        elif clearance_m < 15.0 and status == 'SAFE':
            status = 'CAUTION'

    result = {
        'status': status,
        'vertical_drop_m': round(vertical_m, 2),
        'recommended_scope_ratio': rec_scope,
        'recommended_rode_m': rode_length_m,
        'horizontal_rode_m': round(horiz_rode_m, 1),
        'swing_radius_m': swing_radius_m,
        'hazard_clearance_m': clearance_m,
        'rode_type': rode,
        'bottom': bottom,
        'wind_kt': wind_kt,
    }
    if hazard_dist_m is None:
        result['note'] = 'Swing clearance not checked: pass --hazard-dist-m.'
    return result


def main() -> None:
    p = argparse.ArgumentParser(description='Anchor scope and swing-radius safety calculator.')
    p.add_argument('--depth-m', type=float, required=True, help='lowest water depth during the stay')
    p.add_argument('--bow-height-m', type=float, default=1.2)
    p.add_argument('--tide-rise-m', type=float, default=0.4, help='rise above --depth-m; negative counts as zero')
    p.add_argument('--loa-m', type=float, required=True)
    p.add_argument('--wind-kt', type=float, default=15.0)
    p.add_argument('--rode', choices=('chain', 'mixed'), default='chain')
    p.add_argument('--bottom', choices=sorted(BOTTOM_FACTOR), default='sand')
    p.add_argument('--hazard-dist-m', type=float)
    p.add_argument('--json', action='store_true')
    args = p.parse_args()

    try:
        res = calculate_anchorage(args.depth_m, args.bow_height_m, args.tide_rise_m, args.loa_m, args.wind_kt, args.rode, args.bottom, args.hazard_dist_m)
    except ValueError as e:
        p.error(str(e))
    if args.json:
        print(json.dumps(res, indent=2))
        return
    print(f'Status:          {res["status"]}')
    print(f'Vertical drop:   {res["vertical_drop_m"]} m')
    print(f'Scope ratio:     {res["recommended_scope_ratio"]}:1 ({res["rode_type"]}, {res["bottom"]})')
    print(f'Rode to pay out: {res["recommended_rode_m"]} m')
    print(f'Swing radius:    {res["swing_radius_m"]} m (incl. {args.loa_m} m LOA)')
    if res['hazard_clearance_m'] is not None:
        print(f'Hazard margin:   {res["hazard_clearance_m"]} m')
    if 'note' in res:
        print(f'Note:            {res["note"]}')


if __name__ == '__main__':
    main()
