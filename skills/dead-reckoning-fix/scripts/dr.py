#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

# Rhumb-line (constant bearing) sailing on a spherical Earth, 1 NM = 1 arcminute of latitude.
R_NM = 10800.0 / math.pi


def _finite(**vals: float) -> None:
    for k, v in vals.items():
        if not math.isfinite(v):
            raise ValueError(f'{k} must be finite')


def _check_pos(lat: float, lon: float) -> None:
    _finite(lat=lat, lon=lon)
    if abs(lat) >= 90 or abs(lon) > 180:
        raise ValueError('latitude must be within (-90, 90) and longitude within [-180, 180]')


def _wrap_lon(lon: float) -> float:
    return (lon + 180.0) % 360.0 - 180.0 if lon != 180.0 else 180.0


def rhumb_destination(lat: float, lon: float, course_deg: float, dist_nm: float) -> tuple[float, float]:
    return _destination(lat, lon, course_deg, dist_nm)[:2]


def _destination(lat: float, lon: float, course_deg: float, dist_nm: float) -> tuple[float, float, float]:
    """Return (lat, wrapped lon, unwrapped longitude change in degrees)."""
    _check_pos(lat, lon)
    _finite(course=course_deg, dist=dist_nm)
    if dist_nm < 0:
        raise ValueError('distance must be non-negative')
    d = dist_nm / R_NM
    th = math.radians(course_deg)
    phi1 = math.radians(lat)
    phi2 = phi1 + d * math.cos(th)
    if abs(phi2) >= math.pi / 2:
        raise ValueError('track passes a pole; rhumb line undefined')
    dphi = phi2 - phi1
    if abs(dphi) > 1e-12:
        dpsi = math.log(math.tan(math.pi / 4 + phi2 / 2) / math.tan(math.pi / 4 + phi1 / 2))
        q = dphi / dpsi
    else:
        q = math.cos(phi1)
    dlon = d * math.sin(th) / q
    dlon_deg = math.degrees(dlon)
    if not (math.isfinite(dlon_deg) and math.isfinite(phi2)):
        raise ValueError('result is not finite; inputs out of range')
    return math.degrees(phi2), _wrap_lon(lon + dlon_deg), dlon_deg


def rhumb_inverse(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Return (bearing_deg, distance_nm) along the rhumb line."""
    _check_pos(lat1, lon1)
    _check_pos(lat2, lon2)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlon = math.radians(lon2 - lon1)
    if dlon > math.pi:
        dlon -= 2 * math.pi
    elif dlon < -math.pi:
        dlon += 2 * math.pi
    dpsi = math.log(math.tan(math.pi / 4 + phi2 / 2) / math.tan(math.pi / 4 + phi1 / 2))
    q = dphi / dpsi if abs(dphi) > 1e-12 else math.cos(phi1)
    dist = math.hypot(dphi, q * dlon) * R_NM
    brg = math.degrees(math.atan2(dlon, dpsi)) % 360.0
    return brg, dist


def dead_reckon(lat: float, lon: float, course_deg: float, speed_kt: float, hours: float,
                obs_lat: float | None = None, obs_lon: float | None = None) -> dict[str, Any]:
    _finite(speed=speed_kt, hours=hours)
    if speed_kt < 0 or hours < 0:
        raise ValueError('speed and hours must be non-negative')
    dist = speed_kt * hours
    dr_lat, dr_lon, track_dlon = _destination(lat, lon, course_deg, dist)
    if abs(round(dr_lat, 5)) >= 90:
        raise ValueError('DR position is at a pole to reporting precision (5 decimals)')
    res: dict[str, Any] = {
        'method': 'rhumb-line',
        'distance_nm': round(dist, 3),
        'dr_lat': round(dr_lat, 5),
        'dr_lon': round(dr_lon, 5),
    }
    if (obs_lat is None) != (obs_lon is None):
        raise ValueError('provide both observed latitude and longitude')
    if obs_lat is not None and obs_lon is not None:
        if hours <= 0:
            raise ValueError('hours must be positive to compute drift')
        if abs(track_dlon) >= 180.0:
            raise ValueError('set and drift unsupported when the DR track spans 180 degrees of longitude or more')
        set_deg, off_nm = rhumb_inverse(dr_lat, dr_lon, obs_lat, obs_lon)
        res['set_deg'] = round(set_deg, 1) % 360.0 if off_nm > 1e-9 else 0.0
        res['offset_nm'] = round(off_nm, 3)
        res['drift_kt'] = round(off_nm / hours, 3)
    for k, v in res.items():
        if isinstance(v, float) and not math.isfinite(v):
            raise ValueError(f'result {k} is not finite; inputs out of range')
    return res


def main() -> None:
    p = argparse.ArgumentParser(description='Dead-reckoning position (rhumb line) with optional set and drift from an observed fix.')
    p.add_argument('--lat', type=float, required=True)
    p.add_argument('--lon', type=float, required=True)
    p.add_argument('--course-deg', type=float, required=True, help='Course made good, true')
    p.add_argument('--speed-kt', type=float, required=True)
    p.add_argument('--hours', type=float, required=True)
    p.add_argument('--obs-lat', type=float)
    p.add_argument('--obs-lon', type=float)
    p.add_argument('--json', action='store_true')
    a = p.parse_args()
    try:
        res = dead_reckon(a.lat, a.lon, a.course_deg, a.speed_kt, a.hours, a.obs_lat, a.obs_lon)
    except ValueError as e:
        p.error(str(e))
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f'DR ({res["method"]}): {res["dr_lat"]}, {res["dr_lon"]} after {res["distance_nm"]} NM')
        if 'set_deg' in res:
            print(f'Set {res["set_deg"]} deg true, drift {res["drift_kt"]} kt (offset {res["offset_nm"]} NM)')


if __name__ == '__main__':
    main()
