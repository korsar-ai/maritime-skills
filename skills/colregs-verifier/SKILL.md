---
name: colregs-verifier
description: Deterministic IMO COLREGs (1972) right-of-way, Rule 18 vessel hierarchy, crossing/head-on/overtaking encounter, restricted visibility (fog, Rule 19), and sound-signal verifier. Use whenever answering maritime right-of-way, give-way vs stand-on, or navigation rules questions so the agent never hallucinates COLREGs.
---

# COLREGs Verifier (IMO 1972)

Never guess maritime right-of-way from memory alone. Run the deterministic verifier to identify the exact COLREGs rule, give-way vs. stand-on obligation, and required maneuver.

## Visibility

Every encounter verdict without `--not-in-sight` assumes the vessels are **in sight of one another** (Rule 11). In or near restricted visibility (fog, mist, heavy rain) while you cannot see the other vessel, pass `--not-in-sight`: Rule 19 applies and neither vessel stands on. Omit it once she is in sight.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
# Power-driven crossing (target 45° on your starboard bow):
python3 scripts/colregs.py --own power --target power --relative-bearing 45

# Rule 18 hierarchy (sailing vs restricted in ability to maneuver):
python3 scripts/colregs.py --own sailing --target ram

# Sailing vessels (Rule 12):
python3 scripts/colregs.py --own sailing --target sailing --own-tack port --target-tack starboard

# Vessel coming up from astern (target bearing 180°), whatever the vessel types:
python3 scripts/colregs.py --own power --target sailing --relative-bearing 180
```

```text
rule: COLREGs Rule 13 (Being Overtaken)
own_role: stand-on
action: Target is assumed to be closing from astern (>22.5° abaft your beam): maintain course and speed (Rule 17), and take avoiding action if she fails to keep clear.
note: If you are overtaking, or overtook this vessel and are not yet finally past and clear, pass --overtaking (Rule 13(d)).
```

A `--relative-bearing` more than 112.5° and less than 247.5° means the target is treated as overtaking you. A bearing alone cannot show who is closing: if you are overtaking, or overtook this vessel and are not yet finally past and clear, pass `--overtaking` (Rule 13(d)).

```bash
# Fog: other vessel detected 45° on your port bow, not in sight (Rule 19):
python3 scripts/colregs.py --own power --target power --relative-bearing 315 --not-in-sight
```

```bash
# Sound signal lookup:
python3 scripts/colregs.py --signal 5-short
```

## Safety Disclaimer
Always state that COLREGs Rule 2 (Responsibility) and Rule 8 (Action to avoid collision) override mechanical right-of-way whenever collision risk persists.
