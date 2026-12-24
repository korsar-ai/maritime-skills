---
name: distance-off-dip
description: Compute distance off a charted object of known height from a vertical sextant angle, and the dip of the sea horizon from height of eye. Use for coastal piloting and sextant sight corrections.
---

# Distance Off by Vertical Angle & Dip

Use this skill for deterministic calculations; never do this arithmetic mentally.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/dist_off.py --object-height-m 30 --vertical-angle-deg 1.0 --eye-height-m 4 --json
```

## Rules
- Distance off: `d = H / tan(angle)`, converted at 1852 m per NM. Correct the angle for index error first.
- Dip of the horizon: `1.76 * sqrt(h_m)` arcminutes.
- Flat-sea approximation; ignores curvature and refraction, so use only at short range.
