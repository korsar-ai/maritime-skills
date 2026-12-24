---
name: nmea-signalk-debug
description: Validate and decode raw NMEA 0183 sentences (RMC, MWV, HDT, DBT), look up NMEA 2000 PGNs with SignalK path mappings, and diagnose marine CAN/serial bus faults. Use when debugging boat electronics, autopilots, AIS receivers, or SignalK servers.
---

# NMEA 0183 / NMEA 2000 & SignalK Debugger

Use this skill to verify checksums, decode raw NMEA sentences, map NMEA 2000 PGNs to SignalK paths, and troubleshoot marine bus issues.

A wrong checksum is reported as `checksum_valid: false`. A sentence that cannot be parsed (no `$`/`!`, truncated, non-numeric or out-of-range field) exits 2 with no result.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
# Decode & checksum-verify an NMEA 0183 sentence:
python3 scripts/nmea_debug.py --nmea '$GPRMC,123519,A,4330.486,N,01626.412,E,008.2,175.4,171226,003.1,E*7F'

# Look up an NMEA 2000 PGN + SignalK mapping:
python3 scripts/nmea_debug.py --pgn 130306
```
