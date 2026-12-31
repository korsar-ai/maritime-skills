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

## Draught-constrained vessels (`cbd`)

A vessel constrained by her draught is still power-driven (Rule 3(h)):

- `--own cbd` gives way to sailing and fishing vessels (Rule 18(a)) and follows the head-on and crossing rules against `power` or another `cbd` (Rules 14 and 15).
- `power`, `sailing` or `fishing` against `--target cbd` gets `own_role: not-impede` (Rule 18(d)(i)): leave her room early. It is not a stand-on verdict, and the steering rules still apply once there is risk of collision (Rule 8(f)), so relay the whole `action` text.

Narrow channels and traffic lanes (Rules 9 and 10) are not modelled.

```bash
# CBD on your port bow:
python3 scripts/colregs.py --own power --target cbd --relative-bearing 315
```

```text
rule: COLREGs Rule 18(d) (Vessel Constrained by Her Draught)
own_role: not-impede
action: You must not impede her safe passage (Rule 18(d)(i)): act early to leave her enough sea room (Rule 8(f)(i)). The duty continues if risk of collision develops (Rule 8(f)(ii)). She is on your port side: she must give way (Rule 15) once there is risk of collision, but your duty not to impede remains. Do not alter course to port (Rule 17(c)).
note: She remains bound by the steering rules (Rule 8(f)(iii)). The duty not to impede applies if the circumstances admit, to a CBD showing the Rule 28 signals. Narrow channels and traffic lanes (Rules 9 and 10) are not modelled and can change the duties.
```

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
