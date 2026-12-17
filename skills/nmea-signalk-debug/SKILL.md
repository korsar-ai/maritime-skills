---
name: nmea-signalk-debug
description: Validate and decode raw NMEA 0183 sentences (RMC, GGA, MWV, HDT, DBT, VTG), look up NMEA 2000 PGNs with SignalK path mappings, and diagnose marine CAN/serial bus faults. Use when debugging boat electronics, autopilots, AIS receivers, or SignalK servers.
---

# NMEA 0183 / NMEA 2000 & SignalK Debugger

Use this skill to verify checksums, decode raw NMEA sentences, map NMEA 2000 PGNs to SignalK paths, and troubleshoot marine bus issues.

## Command

```bash
# Decode & checksum-verify an NMEA 0183 sentence:
python3 skills/nmea-signalk-debug/scripts/nmea_debug.py --nmea '$GPRMC,123519,A,4330.486,N,01626.412,E,008.2,175.4,171226,003.1,E*6E'

# Look up an NMEA 2000 PGN + SignalK mapping:
python3 skills/nmea-signalk-debug/scripts/nmea_debug.py --pgn 130306
```
