#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

PLACES: dict[str, tuple[str, float, float]] = {
    'rijeka': ('Rijeka / Kvarner Bay', 45.3271, 14.4422),
    'kvarner': ('Kvarner Channel', 44.9500, 14.3000),
    'pula': ('Pula', 44.8666, 13.8496),
    'rovinj': ('Rovinj', 45.0812, 13.6387),
    'zadar': ('Zadar Channel', 44.1194, 15.2314),
    'kornati': ('Kornati Archipelago', 43.8050, 15.3350),
    'sibenik': ('Šibenik / Zlarin', 43.7350, 15.8952),
    'split': ('Split Channel', 43.5081, 16.4402),
    'hvar': ('Hvar / Pakleni Islands', 43.1729, 16.4411),
    'vis': ('Vis', 43.0614, 16.1836),
    'korcula': ('Korčula / Pelješac Channel', 42.9614, 17.1358),
    'dubrovnik': ('Dubrovnik / Elaphiti', 42.6507, 18.0944),
}


def classify_adriatic_wind(deg: float, gust_kt: float) -> str:
    d = deg % 360.0
    if 15.0 <= d <= 80.0:
        regime = 'Bora (NE — katabatic gusts, steep short chop)'
    elif 110.0 <= d <= 175.0:
        regime = 'Jugo (SE — long fetch swell, building seas)'
    elif 280.0 <= d <= 340.0:
        regime = 'Maestral (NW — thermal afternoon breeze)'
    elif 185.0 <= d <= 255.0:
        regime = 'Lebić / Garbin (SW — exposed western harbours)'
    else:
        regime = 'Variable / Transitional'
    if gust_kt >= 34.0:
        return f'GALE {regime}'
    return regime


def assess_passage(max_wind_kt: float, max_gust_kt: float, max_wave_m: float) -> tuple[str, str]:
    if max_gust_kt >= 34.0 or max_wave_m >= 2.5:
        return 'NO-GO', 'Gale-force gusts or heavy seas — stay in sheltered harbour.'
    if max_gust_kt >= 22.0 or max_wind_kt >= 18.0 or max_wave_m >= 1.25:
        return 'CAUTION', 'Fresh breeze or moderate chop — verify shelter and crew readiness.'
    return 'GO', 'Favorable coastal conditions; maintain normal watch and VHF monitoring.'


def fetch_json(url: str, timeout: int = 15) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={'User-Agent': 'korsar-maritime-skills/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def summarize_forecast(name: str, lat: float, lon: float, weather: dict[str, Any], marine: dict[str, Any], hours: int = 24) -> dict[str, Any]:
    wh = weather.get('hourly') or {}
    mh = marine.get('hourly') or {}
    winds = [float(x) for x in (wh.get('wind_speed_10m') or [])[:hours] if x is not None]
    gusts = [float(x) for x in (wh.get('wind_gusts_10m') or [])[:hours] if x is not None]
    dirs = [float(x) for x in (wh.get('wind_direction_10m') or [])[:hours] if x is not None]
    waves = [float(x) for x in (mh.get('wave_height') or [])[:hours] if x is not None]
    periods = [float(x) for x in (mh.get('wave_period') or [])[:hours] if x is not None]

    max_wind = round(max(winds, default=0.0), 1)
    max_gust = round(max(gusts, default=max_wind), 1)
    peak_idx = gusts.index(max(gusts)) if gusts else 0
    peak_dir = round(dirs[peak_idx], 0) if peak_idx < len(dirs) else 0.0
    max_wave = round(max(waves, default=0.0), 2)
    dom_period = round(periods[waves.index(max(waves))], 1) if (waves and periods and waves.index(max(waves)) < len(periods)) else 0.0

    verdict, advice = assess_passage(max_wind, max_gust, max_wave)
    regime = classify_adriatic_wind(peak_dir, max_gust)
    return {
        'place': name,
        'lat': round(lat, 4),
        'lon': round(lon, 4),
        'window_hours': hours,
        'generated_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'verdict': verdict,
        'advice': advice,
        'max_wind_kt': max_wind,
        'max_gust_kt': max_gust,
        'peak_wind_dir_deg': int(peak_dir),
        'wind_regime': regime,
        'max_wave_m': max_wave,
        'wave_period_s': dom_period,
        'live_chart_url': f'https://map.korsar.ai/#10/{lat:.4f}/{lon:.4f}',
    }


def fetch_brief(name: str, lat: float, lon: float, hours: int = 24, fetcher=fetch_json) -> dict[str, Any]:
    w_q = urllib.parse.urlencode({
        'latitude': f'{lat:.4f}',
        'longitude': f'{lon:.4f}',
        'hourly': 'wind_speed_10m,wind_gusts_10m,wind_direction_10m',
        'wind_speed_unit': 'kn',
        'forecast_days': max(1, math.ceil(hours / 24)),
    })
    m_q = urllib.parse.urlencode({
        'latitude': f'{lat:.4f}',
        'longitude': f'{lon:.4f}',
        'hourly': 'wave_height,wave_period',
        'forecast_days': max(1, math.ceil(hours / 24)),
    })
    weather = fetcher(f'https://api.open-meteo.com/v1/forecast?{w_q}')
    marine = fetcher(f'https://marine-api.open-meteo.com/v1/marine?{m_q}')
    return summarize_forecast(name, lat, lon, weather, marine, hours=hours)


def main() -> None:
    p = argparse.ArgumentParser(description='Live Adriatic marine weather & passage brief.')
    p.add_argument('--place', choices=sorted(PLACES), help='Named Adriatic harbour or channel')
    p.add_argument('--lat', type=float, help='Latitude (decimal degrees)')
    p.add_argument('--lon', type=float, help='Longitude (decimal degrees)')
    p.add_argument('--hours', type=int, default=24, help='Forecast window in hours (default 24)')
    p.add_argument('--json', action='store_true', help='Emit JSON output')
    args = p.parse_args()

    if args.place:
        name, lat, lon = PLACES[args.place]
    elif args.lat is not None and args.lon is not None:
        name, lat, lon = f'{args.lat:.4f}N, {args.lon:.4f}E', args.lat, args.lon
    else:
        name, lat, lon = PLACES['split']

    res = fetch_brief(name, lat, lon, hours=max(1, min(args.hours, 120)))
    if args.json:
        print(json.dumps(res, indent=2))
        return
    print(f'{res["place"]} ({res["lat"]}N, {res["lon"]}E) — Next {res["window_hours"]}h')
    print(f'Verdict:     {res["verdict"]} — {res["advice"]}')
    print(f'Wind:        up to {res["max_wind_kt"]} kt, gusts {res["max_gust_kt"]} kt from {res["peak_wind_dir_deg"]}°T')
    print(f'Regime:      {res["wind_regime"]}')
    print(f'Sea state:   max wave {res["max_wave_m"]} m @ {res["wave_period_s"]} s')
    print(f'Live chart:  {res["live_chart_url"]}')


if __name__ == '__main__':
    main()
