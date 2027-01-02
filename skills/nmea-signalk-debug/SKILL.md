---
name: nmea-signalk-debug
description: Validate and decode raw NMEA 0183 sentences (RMC, GGA, MWV, HDT, DBT), look up NMEA 2000 PGNs with SignalK path mappings, and diagnose marine CAN/serial bus faults. Use when debugging boat electronics, autopilots, AIS receivers, or SignalK servers.
---

# NMEA 0183 / NMEA 2000 & SignalK Debugger

Use this skill to verify checksums, decode raw NMEA sentences, map NMEA 2000 PGNs to SignalK paths, and troubleshoot marine bus issues.

A wrong checksum is reported as `checksum_valid: false`. A sentence that cannot be parsed (no `$`/`!`, truncated, non-numeric or out-of-range field) exits 2 with no result.

A GGA sentence answers "does my GPS have a fix?". `fix_quality` 0 or empty means no fix: `lat`, `lon`, `altitude_m` and `geoid_separation_m` are null even if the receiver still sends its last values. `valid` is true only for quality 1–5 with a position; 6 (dead reckoning), 7 (manual) and 8 (simulator) keep the position with `valid: false`. `signalk` lists only the paths that have a value. `valid` describes the fix, not the transmission: also check `checksum_valid` before trusting the data.

An RMC sentence gives a position, speed and course only with status `A`. With status `V` (void) or empty, `lat`, `lon`, `sog_kt` and `cog_deg` are null even if the receiver still sends values (they remain in `fields`). `valid` is true only for `A` with a position, and `signalk` lists only the paths that have a value. The mode indicator is not read, and `checksum_valid` still needs checking.

An MWV sentence's reference field picks the SignalK paths: `R` gives `environment.wind.angleApparent` and `speedApparent`, `T` gives `environment.wind.angleTrueWater` and `speedTrue`, and an empty field gives `reference: unknown` and no paths. The decoded values are not converted to SignalK units: the angle stays 0–360° (SignalK wants radians, port negative, so 315° is -45°) and the speed stays in the sentence's `units` (SignalK wants m/s).

PGN 130306 carries its own Reference field, so the lookup lists the paths for each value. "True (water referenced)" has no mapping in Signal K's n2k-signalk, so none is named.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
# Decode & checksum-verify an NMEA 0183 sentence:
python3 scripts/nmea_debug.py --nmea '$GPRMC,123519,A,4330.486,N,01626.412,E,008.2,175.4,171226,003.1,E*7F'

# Check the GPS fix (GGA):
python3 scripts/nmea_debug.py --nmea '$GPGGA,123519,4330.486,N,01626.412,E,1,08,0.9,2.4,M,43.9,M,,*4C'

# Decode true wind (MWV reference T):
python3 scripts/nmea_debug.py --nmea '$WIMWV,045.0,T,12.5,N,A*12'

# Look up an NMEA 2000 PGN + SignalK mapping:
python3 scripts/nmea_debug.py --pgn 130306
```
