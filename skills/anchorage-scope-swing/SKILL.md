---
name: anchorage-scope-swing
description: Calculate safe anchor chain/rode scope, horizontal swing radius, and hazard clearance for a vessel given water depth, bow roller height, wind speed, bottom type, and vessel length. Use for anchorage planning and overnight swing checks.
---

# Anchorage Scope & Swing Radius Calculator

Use this skill to compute minimum safe anchor rode length and worst-case 360° swing radius before dropping the hook.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/anchorage.py \
  --depth-m 6.5 --bow-height-m 1.4 --tide-rise-m 0.5 --loa-m 12.5 \
  --wind-kt 24 --rode chain --bottom sand --hazard-dist-m 55
```

## Notes
- Scope is always calculated from **vertical distance = water depth + bow roller height + expected tide rise**, never water depth alone.
- `--depth-m` is the lowest water depth during the stay and `--tide-rise-m` is the rise above it: rode length is sized for high water, swing radius for low water. If the tide will fall, pass the low-water depth as `--depth-m`; a negative rise counts as zero.
- Pass `--hazard-dist-m` (distance from the anchor to the nearest hazard); ask for it if unknown. Without it the status is never `SAFE`: it is `CAUTION` with a note that swing clearance was not checked.
- Rejects non-finite input or results, zero or negative depth and LOA, and negative wind or hazard distance (exit 2). Treat a rejection as no verdict, never as safe.
- In Mediterranean / Adriatic anchorages with tight bays, verify swing clearance against rocks, shoals, and neighboring boats on `https://map.korsar.ai/`.
