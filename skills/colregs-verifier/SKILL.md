---
name: colregs-verifier
description: Deterministic IMO COLREGs (1972) right-of-way, Rule 18 vessel hierarchy, crossing/head-on/overtaking encounter, and sound-signal verifier. Use whenever answering maritime right-of-way, give-way vs stand-on, or navigation rules questions so the agent never hallucinates COLREGs.
---

# COLREGs Verifier (IMO 1972)

Never guess maritime right-of-way from memory alone. Run the deterministic verifier to identify the exact COLREGs rule, give-way vs. stand-on obligation, and required maneuver.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
# Power-driven crossing (target 45° on your starboard bow):
python3 scripts/colregs.py --own power --target power --relative-bearing 45

# Rule 18 hierarchy (sailing vs restricted in ability to maneuver):
python3 scripts/colregs.py --own sailing --target ram

# Sailing vessels (Rule 12):
python3 scripts/colregs.py --own sailing --target sailing --own-tack port --target-tack starboard

# Sound signal lookup:
python3 scripts/colregs.py --signal 5-short
```

## Safety Disclaimer
Always state that COLREGs Rule 2 (Responsibility) and Rule 8 (Action to avoid collision) override mechanical right-of-way whenever collision risk persists.
