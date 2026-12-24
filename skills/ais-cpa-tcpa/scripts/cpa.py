#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

NM_PER_DEG_LAT = 60.0


def compute_cpa_tcpa(
    own_lat: float,
    own_lon: float,
    own_sog_kt: float,
    own_cog_deg: float,
    tgt_lat: float,
    tgt_lon: float,
    tgt_sog_kt: float,
    tgt_cog_deg: float,
) -> dict[str, Any]:
    inputs = (own_lat, own_lon, own_sog_kt, own_cog_deg, tgt_lat, tgt_lon, tgt_sog_kt, tgt_cog_deg)
    if not all(math.isfinite(v) for v in inputs):
        raise ValueError('all positions, speeds and courses must be finite')
    for who, lat, lon, sog, cog in (('own', own_lat, own_lon, own_sog_kt, own_cog_deg),
                                    ('target', tgt_lat, tgt_lon, tgt_sog_kt, tgt_cog_deg)):
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f'{who} position out of range (AIS 91/181 means not available)')
        if not 0 <= sog < 102.3:
            raise ValueError(f'{who} speed must be within [0, 102.3) kt (AIS 102.3 means not available)')
        if not 0 <= cog < 360:
            raise ValueError(f'{who} course must be within [0, 360) (AIS 360 means not available)')
    mean_lat_rad = math.radians((own_lat + tgt_lat) / 2.0)
    dlon = tgt_lon - own_lon
    if abs(dlon) > 180.0:  # shorter way round, across the antimeridian
        dlon -= math.copysign(360.0, dlon)
    dx_nm = dlon * NM_PER_DEG_LAT * math.cos(mean_lat_rad)
    dy_nm = (tgt_lat - own_lat) * NM_PER_DEG_LAT
    range_nm = math.hypot(dx_nm, dy_nm)
    bearing_deg = (math.degrees(math.atan2(dx_nm, dy_nm)) + 360.0) % 360.0
    rel_bearing_deg = (bearing_deg - own_cog_deg + 360.0) % 360.0

    # Velocity components in NM/hour (knots)
    ovx = own_sog_kt * math.sin(math.radians(own_cog_deg))
    ovy = own_sog_kt * math.cos(math.radians(own_cog_deg))
    tvx = tgt_sog_kt * math.sin(math.radians(tgt_cog_deg))
    tvy = tgt_sog_kt * math.cos(math.radians(tgt_cog_deg))

    rvx = tvx - ovx
    rvy = tvy - ovy
    rv2 = rvx * rvx + rvy * rvy

    steady = rv2 < 1e-9  # same velocity: the range never changes
    tcpa_hr = 0.0 if steady else -(dx_nm * rvx + dy_nm * rvy) / rv2
    if abs(tcpa_hr) < 1e-6:  # at CPA now; absorbs floating-point noise around zero
        tcpa_hr = 0.0
    tcpa_min = tcpa_hr * 60.0
    closing = tcpa_hr > 0.0
    if tcpa_hr >= 0.0:
        cpa_nm = math.hypot(dx_nm + rvx * tcpa_hr, dy_nm + rvy * tcpa_hr)
    else:
        cpa_nm = range_nm

    if not all(math.isfinite(v) for v in (range_nm, rv2, tcpa_min, cpa_nm)):
        raise ValueError('result is not finite; inputs out of range')

    if tcpa_min >= 0.0 and cpa_nm <= 0.25 and tcpa_min <= 15.0:
        risk = 'CRITICAL'
    elif tcpa_min >= 0.0 and cpa_nm <= 0.50 and tcpa_min <= 30.0:
        risk = 'WARNING'
    elif tcpa_min >= 0.0 and cpa_nm <= 1.00:
        risk = 'MONITOR'
    else:
        risk = 'CLEAR'

    return {
        'risk': risk,
        'closing': closing,
        'range_nm': round(range_nm, 3),
        'true_bearing_deg': round(bearing_deg, 1),
        'relative_bearing_deg': round(rel_bearing_deg, 1),
        'cpa_nm': round(cpa_nm, 3),
        'tcpa_min': round(tcpa_min, 2),
        'relative_speed_kt': round(math.sqrt(rv2), 2),
    }


def main() -> None:
    p = argparse.ArgumentParser(description='Exact marine CPA/TCPA collision risk calculator.')
    p.add_argument('--own-lat', type=float, required=True)
    p.add_argument('--own-lon', type=float, required=True)
    p.add_argument('--own-sog', type=float, required=True)
    p.add_argument('--own-cog', type=float, required=True)
    p.add_argument('--tgt-lat', type=float, required=True)
    p.add_argument('--tgt-lon', type=float, required=True)
    p.add_argument('--tgt-sog', type=float, required=True)
    p.add_argument('--tgt-cog', type=float, required=True)
    p.add_argument('--json', action='store_true')
    args = p.parse_args()

    try:
        res = compute_cpa_tcpa(args.own_lat, args.own_lon, args.own_sog, args.own_cog, args.tgt_lat, args.tgt_lon, args.tgt_sog, args.tgt_cog)
    except ValueError as e:
        p.error(str(e))
    if args.json:
        print(json.dumps(res, indent=2))
        return
    state = 'closing' if res['closing'] else ('steady' if res['relative_speed_kt'] == 0 else 'opening')
    print(f'Risk:             {res["risk"]} ({state})')
    print(f'Current range:    {res["range_nm"]} NM @ {res["true_bearing_deg"]}°T (rel {res["relative_bearing_deg"]}°)')
    print(f'CPA / TCPA:       {res["cpa_nm"]} NM in {res["tcpa_min"]} min (rel speed {res["relative_speed_kt"]} kt)')


if __name__ == '__main__':
    main()
