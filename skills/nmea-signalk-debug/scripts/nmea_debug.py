#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from typing import Any

PGNS: dict[int, dict[str, Any]] = {
    127250: {'name': 'Vessel Heading', 'signalk': 'navigation.headingTrue / navigation.headingMagnetic', 'fields': ['SID', 'Heading (rad)', 'Deviation', 'Variation', 'Reference']},
    127251: {'name': 'Rate of Turn', 'signalk': 'navigation.rateOfTurn', 'fields': ['SID', 'Rate (rad/s)']},
    127508: {'name': 'Battery Status', 'signalk': 'electrical.batteries.<id>.voltage / current / temperature', 'fields': ['Instance', 'Voltage (0.01V)', 'Current (0.1A)', 'Temp (0.01K)']},
    128259: {'name': 'Speed, Water Referenced', 'signalk': 'navigation.speedThroughWater', 'fields': ['SID', 'STW (0.01 m/s)', 'Sensor type']},
    128267: {'name': 'Water Depth', 'signalk': 'environment.depth.belowTransducer', 'fields': ['SID', 'Depth (0.01 m)', 'Offset (0.001 m)', 'Range']},
    129025: {'name': 'Position, Rapid Update', 'signalk': 'navigation.position', 'fields': ['Latitude (1e-7 deg)', 'Longitude (1e-7 deg)']},
    129026: {'name': 'COG & SOG, Rapid Update', 'signalk': 'navigation.courseOverGroundTrue / speedOverGround', 'fields': ['SID', 'COG Reference', 'COG (1e-4 rad)', 'SOG (0.01 m/s)']},
    130306: {'name': 'Wind Data', 'signalk': 'environment.wind.speedApparent / angleApparent', 'fields': ['SID', 'Wind Speed (0.01 m/s)', 'Wind Angle (1e-4 rad)', 'Reference']},
}


def nmea_checksum(body: str) -> str:
    acc = 0
    for ch in body:
        acc ^= ord(ch)
    return f'{acc:02X}'


def _dm_to_deg(val: str, hemi: str) -> float | None:
    if not val or '.' not in val:
        return None
    dot = val.index('.')
    deg_len = dot - 2
    deg = float(val[:deg_len]) + float(val[deg_len:]) / 60.0
    if hemi.upper() in ('S', 'W'):
        deg = -deg
    return round(deg, 6)


def parse_nmea0183(sentence: str) -> dict[str, Any]:
    s = sentence.strip()
    if not s or s[0] not in ('$', '!'):
        raise ValueError('NMEA sentence must start with $ or !')
    body, _, given = s[1:].partition('*')
    expected = nmea_checksum(body)
    checksum_ok = (given.upper() == expected) if given else False
    parts = body.split(',')
    talker = parts[0][:2]
    msg_type = parts[0][2:]
    decoded: dict[str, Any] = {}

    if msg_type == 'RMC' and len(parts) >= 10:
        decoded = {
            'utc_time': parts[1],
            'valid': parts[2] == 'A',
            'lat': _dm_to_deg(parts[3], parts[4]),
            'lon': _dm_to_deg(parts[5], parts[6]),
            'sog_kt': float(parts[7]) if parts[7] else None,
            'cog_deg': float(parts[8]) if parts[8] else None,
            'date_ddmmyy': parts[9],
            'signalk': ['navigation.position', 'navigation.speedOverGround', 'navigation.courseOverGroundTrue'],
        }
    elif msg_type == 'MWV' and len(parts) >= 6:
        decoded = {
            'wind_angle_deg': float(parts[1]) if parts[1] else None,
            'reference': 'relative/apparent' if parts[2] == 'R' else 'theoretical/true',
            'wind_speed': float(parts[3]) if parts[3] else None,
            'units': {'N': 'knots', 'M': 'm/s', 'K': 'km/h'}.get(parts[4], parts[4]),
            'valid': parts[5] == 'A',
            'signalk': ['environment.wind.angleApparent', 'environment.wind.speedApparent'],
        }
    elif msg_type == 'HDT' and len(parts) >= 2:
        decoded = {'heading_true_deg': float(parts[1]) if parts[1] else None, 'signalk': ['navigation.headingTrue']}
    elif msg_type == 'DBT' and len(parts) >= 4:
        decoded = {'depth_m': float(parts[3]) if parts[3] else None, 'signalk': ['environment.depth.belowTransducer']}

    return {
        'talker': talker,
        'type': msg_type,
        'checksum_valid': checksum_ok,
        'checksum_given': given.upper() or None,
        'checksum_expected': expected,
        'fields': parts[1:],
        'decoded': decoded,
    }


def main() -> None:
    p = argparse.ArgumentParser(description='NMEA 0183 parser & NMEA 2000 PGN / SignalK lookup.')
    p.add_argument('--nmea', help='Raw NMEA 0183 sentence')
    p.add_argument('--pgn', type=int, help='NMEA 2000 PGN number (e.g. 130306)')
    p.add_argument('--json', action='store_true')
    args = p.parse_args()

    if args.nmea:
        res = parse_nmea0183(args.nmea)
    elif args.pgn is not None:
        if args.pgn not in PGNS:
            raise SystemExit(f'Unknown PGN {args.pgn}. Known: {sorted(PGNS)}')
        res = {'pgn': args.pgn, **PGNS[args.pgn]}
    else:
        res = {'known_pgns': sorted(PGNS)}

    print(json.dumps(res, indent=2))


if __name__ == '__main__':
    main()
