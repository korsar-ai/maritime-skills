#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

M_PER_NM = 1852.0


def dip_arcmin(eye_height_m: float) -> float:
    """Dip of the sea horizon in arcminutes: 1.76 * sqrt(h)."""
    if not math.isfinite(eye_height_m) or eye_height_m < 0:
        raise ValueError('eye height must be finite and non-negative')
    return 1.76 * math.sqrt(eye_height_m)


def distance_off(object_height_m: float, vertical_angle_deg: float) -> float:
    """Distance (NM) from a vertical sextant angle to an object of known height (flat-sea, no curvature)."""
    if not math.isfinite(object_height_m) or not math.isfinite(vertical_angle_deg):
        raise ValueError('inputs must be finite')
    if object_height_m <= 0:
        raise ValueError('object height must be positive')
    if not 0 < vertical_angle_deg < 90:
        raise ValueError('vertical angle must be between 0 and 90 degrees')
    t = math.tan(math.radians(vertical_angle_deg))
    if t <= 0:
        raise ValueError('vertical angle too small; result out of range')
    d = object_height_m / t / M_PER_NM
    if not math.isfinite(d):
        raise ValueError('result is not finite; inputs out of range')
    return d


def compute(object_height_m: float, vertical_angle_deg: float, eye_height_m: float = 0.0) -> dict[str, Any]:
    return {
        'dip_arcmin': round(dip_arcmin(eye_height_m), 3),
        'distance_off_nm': round(distance_off(object_height_m, vertical_angle_deg), 3),
        'distance_off_m': round(distance_off(object_height_m, vertical_angle_deg) * M_PER_NM, 1),
        'note': 'Angle must be corrected for index error first. Ignores curvature and refraction; accurate only for short range.',
    }


def main() -> None:
    p = argparse.ArgumentParser(description='Distance off by vertical sextant angle, plus dip of the horizon.')
    p.add_argument('--object-height-m', type=float, required=True, help='Charted height of object above the waterline (m)')
    p.add_argument('--vertical-angle-deg', type=float, required=True, help='Index-corrected angle base-to-top (deg)')
    p.add_argument('--eye-height-m', type=float, default=0.0, help='Height of eye for dip (m)')
    p.add_argument('--json', action='store_true')
    a = p.parse_args()
    try:
        res = compute(a.object_height_m, a.vertical_angle_deg, a.eye_height_m)
    except ValueError as e:
        p.error(str(e))
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f'Distance off: {res["distance_off_nm"]} NM ({res["distance_off_m"]} m); dip {res["dip_arcmin"]}\'')


if __name__ == '__main__':
    main()
