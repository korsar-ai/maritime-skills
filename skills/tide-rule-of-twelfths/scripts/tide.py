#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

# Cumulative fraction of the tidal range completed at the end of each hour of a 6 h half-cycle.
CUMULATIVE_TWELFTHS = [0, 1, 3, 6, 9, 11, 12]


def _finite(**vals: float) -> None:
    for k, v in vals.items():
        if not math.isfinite(v):
            raise ValueError(f'{k} must be finite')


def tide_height(low_m: float, high_m: float, duration_h: float, elapsed_h: float, rising: bool) -> dict[str, Any]:
    """Rule of twelfths, linearly interpolated inside each sixth of the half-cycle.

    elapsed_h is measured from the preceding low water (rising) or high water (falling).
    """
    _finite(low_m=low_m, high_m=high_m, duration_h=duration_h, elapsed_h=elapsed_h)
    if duration_h <= 0:
        raise ValueError('duration_h must be positive')
    if high_m < low_m:
        raise ValueError('high water must not be below low water')
    if elapsed_h < 0 or elapsed_h > duration_h:
        raise ValueError('elapsed_h must be within 0..duration_h')
    pos = elapsed_h / duration_h * 6.0  # in "rule hours"
    i = min(int(pos), 5)
    frac = pos - i
    twelfths = CUMULATIVE_TWELFTHS[i] + frac * (CUMULATIVE_TWELFTHS[i + 1] - CUMULATIVE_TWELFTHS[i])
    done = twelfths / 12.0
    rng = high_m - low_m
    height = low_m + rng * (done if rising else 1.0 - done)
    res = {
        'direction': 'rising' if rising else 'falling',
        'range_m': round(rng, 3),
        'fraction_of_range': round(done, 4),
        'height_m': round(height, 3),
        'note': 'Rule of twelfths is an approximation; use published tidal curves for critical clearances.',
    }
    for k in ('range_m', 'fraction_of_range', 'height_m'):
        if not math.isfinite(res[k]):
            raise ValueError(f'result {k} is not finite; inputs out of range')
    return res


def main() -> None:
    p = argparse.ArgumentParser(description='Tide height by rule of twelfths.')
    p.add_argument('--low-water-m', type=float, required=True)
    p.add_argument('--high-water-m', type=float, required=True)
    p.add_argument('--duration-h', type=float, default=6.0, help='Hours between low and high water (default 6)')
    p.add_argument('--elapsed-h', type=float, required=True, help='Hours since the preceding low (rising) or high (falling) water')
    p.add_argument('--falling', action='store_true', help='Tide is falling (default rising)')
    p.add_argument('--json', action='store_true')
    a = p.parse_args()
    try:
        res = tide_height(a.low_water_m, a.high_water_m, a.duration_h, a.elapsed_h, not a.falling)
    except ValueError as e:
        p.error(str(e))
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f'Tide {res["direction"]}: {res["height_m"]} m ({res["fraction_of_range"] * 100:.1f}% of {res["range_m"]} m range)')


if __name__ == '__main__':
    main()
