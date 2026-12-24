---
name: tide-rule-of-twelfths
description: Estimate tide height at a given time between low and high water using the rule of twelfths with interpolation. Use for under-keel clearance, anchoring depth, and bar or drying-height crossing timing.
---

# Tide Height by Rule of Twelfths

Use this skill for deterministic calculations; never do this arithmetic mentally.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/tide.py --low-water-m 0.5 --high-water-m 3.5 --duration-h 6 --elapsed-h 3 --json
```

## Rules
- Cumulative range by hour: 1/12, 3/12, 6/12, 9/12, 11/12, 12/12 (scaled to `--duration-h`, linearly interpolated within the hour).
- `--elapsed-h` counts from the preceding low water (rising) or high water (`--falling`).
- Always state it is an approximation and cross-check with published tide tables for critical clearances.
