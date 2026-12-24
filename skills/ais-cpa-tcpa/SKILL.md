---
name: ais-cpa-tcpa
description: Compute exact Closest Point of Approach (CPA in nautical miles), Time to CPA (TCPA in minutes), true bearing, range, and collision-risk severity between ownship and a target vessel from lat/lon, SOG, and COG. Use for maritime collision assessment, AIS target triage, and USV watchkeeping.
---

# AIS CPA / TCPA Collision Risk Calculator

Use this skill for deterministic vector math between two moving vessels — never estimate CPA/TCPA mentally.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/cpa.py \
  --own-lat 43.5000 --own-lon 16.4000 --own-sog 8.0 --own-cog 180 \
  --tgt-lat 43.4500 --tgt-lon 16.4400 --tgt-sog 10.0 --tgt-cog 315
```

## Input Ranges
Latitude [-90, 90], longitude [-180, 180], SOG [0, 102.3) kt, COG [0, 360). Anything else, including the AIS "not available" values (91, 181, 102.3, 360), exits 2 with no risk result.

## Risk Thresholds
- `CRITICAL`: CPA ≤ 0.25 NM and 0 ≤ TCPA ≤ 15 min
- `WARNING`: CPA ≤ 0.50 NM and 0 ≤ TCPA ≤ 30 min
- `MONITOR`: CPA ≤ 1.00 NM and TCPA ≥ 0
- `CLEAR`: CPA > 1.00 NM or target already opening (TCPA < 0)

Targets on the same course and speed have TCPA = 0 and are classified by their current range.
