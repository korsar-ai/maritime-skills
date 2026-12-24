---
name: fuel-range-endurance
description: Compute powerboat or motor-sailer range and endurance from fuel on board, burn rate and speed, with a reserve (one-third rule by default) and litre/US gallon/imperial gallon units. Use for passage fuel planning.
---

# Fuel Range & Endurance

Use this skill for deterministic calculations; never do this arithmetic mentally.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/fuel.py --fuel 100 --burn-per-h 10 --speed-kt 6 --json
```

## Rules
- Endurance = fuel / burn rate; range = endurance x speed; usable values apply `--reserve-fraction` (default 1/3).
- `--burn-per-h` must be in the same unit as `--fuel`; `--unit` only affects the litre conversion reported.
- Burn rate must be positive; zero speed gives zero range.
