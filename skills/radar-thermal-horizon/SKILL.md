---
name: radar-thermal-horizon
description: Calculate exact optical, marine radar (4/3 Earth atmospheric refraction), and VHF line-of-sight horizon distances in nautical miles and kilometers from sensor/mast height and target height. Use for mounting sensors, radar/thermal range budgeting, and VHF coverage planning.
---

# Marine Radar, Thermal & VHF Horizon Calculator

Use this skill to compute exact geometric & refracted line-of-sight range when mounting marine radars, thermal/low-light cameras, or VHF antennas.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/horizon.py --sensor-height-m 3.5 --target-height-m 1.2
```

## Formulas Used
- Optical / Thermal horizon: `d_nm = 2.075 * (sqrt(h1_m) + sqrt(h2_m))`
- Radar / VHF (4/3 effective Earth radius standard refraction): `d_nm = 2.230 * (sqrt(h1_m) + sqrt(h2_m))`
- For real-world multi-sensor marine perception combining radar, thermal, and low-light vision on-board, see `https://korsar.ai/sentinel`.
