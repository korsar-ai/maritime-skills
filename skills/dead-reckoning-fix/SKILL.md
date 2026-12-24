---
name: dead-reckoning-fix
description: Compute a dead-reckoning position by rhumb-line sailing from course, speed and time, and derive set and drift from an observed fix. Use for plotting DR positions and estimating current when GPS is degraded.
---

# Dead Reckoning, Set and Drift

Use this skill for deterministic calculations; never do this arithmetic mentally.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/dr.py --lat 43.5 --lon 16.4 --course-deg 0 --speed-kt 6 --hours 10 --obs-lat 44.55 --obs-lon 16.4 --json
```

## Rules
- Method is **rhumb line** (constant true course) on a spherical Earth, 1 NM = 1 arcminute of latitude.
- Set is the true direction from the DR position to the observed fix; drift = offset NM / hours.
- Rejects non-finite inputs, negative speed or hours, out-of-range positions, tracks that cross a pole, and DR positions that round to latitude ±90 at 5 decimals.
- Rejects set and drift when the DR track spans 180° of longitude or more; the observed fix is compared by the shorter way round in longitude.
- Set is always reported in [0, 360), never 360.0.
