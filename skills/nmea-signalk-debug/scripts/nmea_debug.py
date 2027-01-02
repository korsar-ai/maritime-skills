#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
from typing import Any

PGNS: dict[int, dict[str, Any]] = {
    127250: {'name': 'Vessel Heading', 'signalk': 'navigation.headingTrue / navigation.headingMagnetic', 'fields': ['SID', 'Heading (rad)', 'Deviation', 'Variation', 'Reference']},
    127251: {'name': 'Rate of Turn', 'signalk': 'navigation.rateOfTurn', 'fields': ['SID', 'Rate (rad/s)']},
    127508: {'name': 'Battery Status', 'signalk': 'electrical.batteries.<id>.voltage / current / temperature', 'fields': ['Instance', 'Voltage (0.01V)', 'Current (0.1A)', 'Temp (0.01K)']},
    128259: {'name': 'Speed, Water Referenced', 'signalk': 'navigation.speedThroughWater', 'fields': ['SID', 'STW (0.01 m/s)', 'Sensor type']},
    128267: {'name': 'Water Depth', 'signalk': 'environment.depth.belowTransducer', 'fields': ['SID', 'Depth (0.01 m)', 'Offset (0.001 m)', 'Range']},
    129025: {'name': 'Position, Rapid Update', 'signalk': 'navigation.position', 'fields': ['Latitude (1e-7 deg)', 'Longitude (1e-7 deg)']},
    129026: {'name': 'COG & SOG, Rapid Update', 'signalk': 'navigation.courseOverGroundTrue / speedOverGround', 'fields': ['SID', 'COG Reference', 'COG (1e-4 rad)', 'SOG (0.01 m/s)']},
    130306: {'name': 'Wind Data', 'signalk': (
        'by Reference, under environment.wind: Apparent = speedApparent / angleApparent; '
        'True (boat referenced) = speedTrue / angleTrueWater; '
        'True (ground referenced to North) = speedOverGround / directionTrue; '
        'Magnetic = directionMagnetic; True (water referenced) = no mapping'), 'fields': ['SID', 'Wind Speed (0.01 m/s)', 'Wind Angle (1e-4 rad)', 'Reference']},
}


# MWV reference field -> (meaning, Signal K paths). An empty field names no path rather than guessing one.
MWV_REFERENCES = {
    'R': ('relative/apparent', ('environment.wind.angleApparent', 'environment.wind.speedApparent')),
    'T': ('theoretical/true', ('environment.wind.angleTrueWater', 'environment.wind.speedTrue')),
    '': ('unknown', ()),
}

# GGA fix quality 0-8, worded as in Signal K's nmea0183-signalk.
GGA_QUALITY = ('no GPS', 'GNSS Fix', 'DGNSS fix', 'Precise GNSS', 'RTK fixed integer', 'RTK float',
               'Estimated (DR) mode', 'Manual input', 'Simulator mode')

# Decoded GGA key -> Signal K path, listed only when the value is present (lon shares lat's path).
GGA_PATHS = {
    'lat': 'navigation.position',
    'fix_quality': 'navigation.gnss.methodQuality',
    'satellites': 'navigation.gnss.satellites',
    'hdop': 'navigation.gnss.horizontalDilution',
    'altitude_m': 'navigation.gnss.antennaAltitude',
    'geoid_separation_m': 'navigation.gnss.geoidalSeparation',
    'dgps_age_s': 'navigation.gnss.differentialAge',
    'dgps_station_id': 'navigation.gnss.differentialReference',
}


def nmea_checksum(body: str) -> str:
    acc = 0
    for ch in body:
        acc ^= ord(ch)
    return f'{acc:02X}'


def _num(val: str, name: str, low: float = 0.0, high: float = math.inf) -> float | None:
    """A numeric field: None when empty, otherwise finite and within [low, high]."""
    if not val:
        return None
    try:
        x = float(val)
    except ValueError:
        raise ValueError(f'{name} is not a number: {val!r}') from None
    if not (math.isfinite(x) and low <= x <= high):
        raise ValueError(f'{name} out of range: {val!r}')
    return x


def _int(val: str, name: str, high: float = math.inf) -> int | None:
    """A whole-number field: None when empty, otherwise digits only and at most high."""
    if not val:
        return None
    # int() alone would also take '+8', ' 8' and '1_0'.
    if not re.fullmatch(r'[0-9]+', val) or int(val) > high:
        raise ValueError(f'{name} must be a whole number in range: {val!r}')
    return int(val)


def _choice(val: str, name: str, allowed: tuple[str, ...]) -> str:
    if val and val not in allowed:
        raise ValueError(f'{name} must be one of {", ".join(allowed)}: {val!r}')
    return val


def _dm_to_deg(val: str, hemi: str, name: str, hemis: tuple[str, str], limit: float) -> float | None:
    if not val:
        return None
    m = re.fullmatch(r'([0-9]{1,3})([0-9]{2}(?:\.[0-9]*)?)', val)
    if not m or float(m.group(2)) >= 60:
        raise ValueError(f'{name} is not in (d)ddmm.mmm form: {val!r}')
    deg = float(m.group(1)) + float(m.group(2)) / 60.0
    if deg > limit:
        raise ValueError(f'{name} out of range: {val!r}')
    if hemi not in hemis:
        raise ValueError(f'{name} hemisphere must be {" or ".join(hemis)}: {hemi!r}')
    return round(-deg if hemi == hemis[1] else deg, 6)


# Fields needed, including the address, to decode each supported sentence type.
MIN_FIELDS = {'RMC': 10, 'GGA': 15, 'MWV': 6, 'HDT': 2, 'DBT': 4}


def _decode_gga(parts: list[str]) -> dict[str, Any]:
    text = _choice(parts[6], 'fix quality', tuple('012345678'))
    quality = int(text) if text else None
    # Every field is validated before a missing fix blanks it.
    lat = _dm_to_deg(parts[2], parts[3], 'latitude', ('N', 'S'), 90)
    lon = _dm_to_deg(parts[4], parts[5], 'longitude', ('E', 'W'), 180)
    altitude = _num(parts[9], 'altitude', low=-math.inf)
    _choice(parts[10], 'altitude unit', ('M',))
    geoid = _num(parts[11], 'geoid separation', low=-math.inf)
    _choice(parts[12], 'geoid separation unit', ('M',))
    # Receivers may keep sending their last position and height after losing the fix.
    if not quality:
        lat = lon = altitude = geoid = None
    if lat is None or lon is None:
        lat = lon = None
    decoded: dict[str, Any] = {
        'utc_time': parts[1] or None,
        'fix_quality': quality,
        'fix_quality_text': None if quality is None else GGA_QUALITY[quality],
        # 6-8 (dead reckoning, manual, simulator) are positions but not satellite fixes.
        'valid': lat is not None and quality in (1, 2, 3, 4, 5),
        'lat': lat,
        'lon': lon,
        'satellites': _int(parts[7], 'satellites'),
        'hdop': _num(parts[8], 'HDOP'),
        'altitude_m': altitude,
        'geoid_separation_m': geoid,
        'dgps_age_s': _num(parts[13], 'DGPS age'),
        'dgps_station_id': _int(parts[14], 'DGPS station ID', high=1023),
    }
    decoded['signalk'] = [path for key, path in GGA_PATHS.items() if decoded[key] is not None]
    return decoded


# Decoded RMC key -> Signal K path, listed only when the value is present (lon shares lat's path).
RMC_PATHS = {
    'lat': 'navigation.position',
    'sog_kt': 'navigation.speedOverGround',
    'cog_deg': 'navigation.courseOverGroundTrue',
}


def _decode_rmc(parts: list[str]) -> dict[str, Any]:
    status = _choice(parts[2], 'status', ('A', 'V'))
    # Every field is validated before a void status blanks it.
    lat = _dm_to_deg(parts[3], parts[4], 'latitude', ('N', 'S'), 90)
    lon = _dm_to_deg(parts[5], parts[6], 'longitude', ('E', 'W'), 180)
    sog = _num(parts[7], 'speed over ground')
    cog = _num(parts[8], 'course over ground', high=360)
    # A void sentence may still carry the last or an estimated position, speed and course.
    if status != 'A':
        lat = lon = sog = cog = None
    if lat is None or lon is None:
        lat = lon = None
    decoded: dict[str, Any] = {
        'utc_time': parts[1],
        'valid': lat is not None,
        'lat': lat,
        'lon': lon,
        'sog_kt': sog,
        'cog_deg': cog,
        'date_ddmmyy': parts[9],
    }
    decoded['signalk'] = [path for key, path in RMC_PATHS.items() if decoded[key] is not None]
    return decoded


def parse_nmea0183(sentence: str) -> dict[str, Any]:
    s = sentence.strip()
    if not s or s[0] not in ('$', '!'):
        raise ValueError('NMEA sentence must start with $ or !')
    body, _, given = s[1:].partition('*')
    if not body.isascii():
        raise ValueError('NMEA sentence must be ASCII')
    expected = nmea_checksum(body)
    checksum_ok = (given.upper() == expected) if given else False
    parts = body.split(',')
    if not parts[0].isalnum():
        raise ValueError(f'NMEA sentence has no valid address field: {parts[0]!r}')
    talker = parts[0][:2]
    msg_type = parts[0][2:]
    if len(parts) < MIN_FIELDS.get(msg_type, 0):
        raise ValueError(f'{msg_type} sentence has too few fields')
    decoded: dict[str, Any] = {}

    if msg_type == 'RMC':
        decoded = _decode_rmc(parts)
    elif msg_type == 'GGA':
        decoded = _decode_gga(parts)
    elif msg_type == 'MWV':
        units = _choice(parts[4], 'wind speed unit', ('N', 'M', 'K', 'S'))
        reference, paths = MWV_REFERENCES[_choice(parts[2], 'wind reference', ('R', 'T'))]
        decoded = {
            'wind_angle_deg': _num(parts[1], 'wind angle', high=360),
            'reference': reference,
            'wind_speed': _num(parts[3], 'wind speed'),
            'units': {'N': 'knots', 'M': 'm/s', 'K': 'km/h', 'S': 'mph'}.get(units, units),
            'valid': _choice(parts[5], 'status', ('A', 'V')) == 'A',
            'signalk': list(paths),
        }
    elif msg_type == 'HDT':
        decoded = {'heading_true_deg': _num(parts[1], 'heading', high=360), 'signalk': ['navigation.headingTrue']}
    elif msg_type == 'DBT':
        decoded = {'depth_m': _num(parts[3], 'depth'), 'signalk': ['environment.depth.belowTransducer']}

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
    source = p.add_mutually_exclusive_group()
    source.add_argument('--nmea', help='Raw NMEA 0183 sentence')
    source.add_argument('--pgn', type=int, help='NMEA 2000 PGN number (e.g. 130306)')
    p.add_argument('--json', action='store_true')
    args = p.parse_args()

    if args.nmea is not None:
        try:
            res = parse_nmea0183(args.nmea)
        except ValueError as e:
            p.error(str(e))
    elif args.pgn is not None:
        if args.pgn not in PGNS:
            p.error(f'Unknown PGN {args.pgn}. Known: {sorted(PGNS)}')
        res = {'pgn': args.pgn, **PGNS[args.pgn]}
    else:
        res = {'known_pgns': sorted(PGNS)}

    print(json.dumps(res, indent=2))


if __name__ == '__main__':
    main()
