#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

KM_PER_NM = 1.852


def compute_horizon(sensor_height_m: float, target_height_m: float = 0.0) -> dict[str, Any]:
    if not (math.isfinite(sensor_height_m) and math.isfinite(target_height_m)):
        raise ValueError('Heights must be finite')
    if sensor_height_m < 0 or target_height_m < 0:
        raise ValueError('Heights must be non-negative')
    root_sum = math.sqrt(sensor_height_m) + math.sqrt(target_height_m)
    optical_nm = 2.075 * root_sum
    radar_vhf_nm = 2.230 * root_sum
    return {
        'sensor_height_m': sensor_height_m,
        'target_height_m': target_height_m,
        'optical_thermal_horizon_nm': round(optical_nm, 2),
        'optical_thermal_horizon_km': round(optical_nm * KM_PER_NM, 2),
        'radar_vhf_horizon_nm': round(radar_vhf_nm, 2),
        'radar_vhf_horizon_km': round(radar_vhf_nm * KM_PER_NM, 2),
        'note': 'Standard atmosphere; sea clutter, rain attenuation, and low thermal contrast can reduce practical detection range below geometric horizon.',
    }


def main() -> None:
    p = argparse.ArgumentParser(description='Optical, thermal, radar, and VHF marine horizon calculator.')
    p.add_argument('--sensor-height-m', type=float, required=True, help='Height of camera/radar/antenna above waterline (m)')
    p.add_argument('--target-height-m', type=float, default=0.0, help='Height of target above waterline (m)')
    p.add_argument('--json', action='store_true')
    args = p.parse_args()

    try:
        res = compute_horizon(args.sensor_height_m, args.target_height_m)
    except ValueError as e:
        p.error(str(e))
    if args.json:
        print(json.dumps(res, indent=2))
        return
    print(f'Sensor {args.sensor_height_m} m -> Target {args.target_height_m} m:')
    print(f'  Optical / Thermal horizon: {res["optical_thermal_horizon_nm"]} NM ({res["optical_thermal_horizon_km"]} km)')
    print(f'  Radar / VHF (4/3 Earth):   {res["radar_vhf_horizon_nm"]} NM ({res["radar_vhf_horizon_km"]} km)')


if __name__ == '__main__':
    main()
