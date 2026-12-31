#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from typing import Any

# Lower rank = higher priority (stand-on over higher rank) per COLREGs Rule 18
HIERARCHY: dict[str, tuple[int, str]] = {
    'nuc': (1, 'Vessel Not Under Command (NUC)'),
    'ram': (2, 'Vessel Restricted in Ability to Maneuver (RAM)'),
    'cbd': (3, 'Vessel Constrained by Her Draft (CBD)'),
    'fishing': (4, 'Vessel Engaged in Fishing'),
    'sailing': (5, 'Sailing Vessel'),
    'power': (6, 'Power-Driven Vessel'),
    'seaplane': (7, 'Seaplane'),
    'wig': (8, 'Wing-in-Ground Craft (WIG)'),
}

SIGNALS: dict[str, dict[str, str]] = {
    '1-short': {'rule': 'Rule 34(a)', 'meaning': 'I am altering my course to starboard.'},
    '2-short': {'rule': 'Rule 34(a)', 'meaning': 'I am altering my course to port.'},
    '3-short': {'rule': 'Rule 34(a)', 'meaning': 'I am operating astern propulsion.'},
    '5-short': {'rule': 'Rule 34(d)', 'meaning': 'Doubt / danger signal: I do not understand your intentions or doubt you are taking sufficient action to avoid collision.'},
    '1-prolonged': {'rule': 'Rule 34(e) / 35(a)', 'meaning': 'Approaching a bend with obscured view, OR power-driven vessel making way in restricted visibility (every <=2 min).'},
    '2-prolonged': {'rule': 'Rule 35(b)', 'meaning': 'Power-driven vessel underway but stopped and making no way in restricted visibility (every <=2 min).'},
    '1-prolonged-2-short': {'rule': 'Rule 35(c)', 'meaning': 'NUC, RAM, CBD, sailing, fishing, or towing vessel in restricted visibility (every <=2 min).'},
}


def _power_crossing(relative_bearing: float) -> dict[str, Any]:
    """Rules 14 and 15 between power-driven vessels, for a bearing outside the astern sector."""
    rb = relative_bearing % 360.0
    if rb <= 6.0 or rb >= 354.0:
        return {
            'rule': 'COLREGs Rule 14 (Head-On Situation)',
            'own_role': 'both-give-way',
            'action': 'Alter course to STARBOARD so each vessel passes on the port side of the other. Sound 1 short blast if in sight.',
            'note': 'When in doubt whether a head-on situation exists, assume it does.',
        }
    if 6.0 < rb <= 112.5:
        return {
            'rule': 'COLREGs Rule 15 (Crossing Situation)',
            'own_role': 'give-way',
            'action': 'Target is on your starboard side: keep out of the way, avoid crossing ahead of her (alter course to starboard to pass astern or reduce speed).',
            'note': 'Make an early, substantial maneuver readily apparent visually and on radar (Rule 8 & 16).',
        }
    return {
        'rule': 'COLREGs Rule 15 (Crossing Situation)',
        'own_role': 'stand-on',
        'action': 'Target is on your port side: maintain course and speed (Rule 17). If give-way fails to act, never alter course to port for a vessel on your own port side (Rule 17(c)).',
        'note': 'Sound 5 short blasts (Rule 34(d)) if in doubt.',
    }


CBD_CAVEAT = (
    'The duty not to impede applies if the circumstances admit, to a CBD showing the Rule 28 signals. '
    'Narrow channels and traffic lanes (Rules 9 and 10) are not modelled and can change the duties.'
)


def _own_cbd(target: str, relative_bearing: float | None) -> dict[str, Any]:
    """CBD meeting a power-driven (including another CBD), sailing or fishing vessel."""
    if target in ('sailing', 'fishing'):
        res = {
            'rule': 'COLREGs Rule 18 (Responsibilities Between Vessels)',
            'own_role': 'give-way',
            'action': f'You are power-driven (Rule 3(h)): keep out of the way of the {HIERARCHY[target][1]} (Rule 18(a)), '
                      'with early and substantial action (Rule 8 & 16).',
            'note': '',
        }
    elif relative_bearing is None:
        res = {
            'rule': 'COLREGs Rule 2 & 8',
            'own_role': 'precaution',
            'action': 'Provide --relative-bearing (0-359° relative to own bow) to classify crossing/head-on geometry.',
            'note': 'Both vessels are power-driven (Rule 3(h)).',
        }
    else:
        res = _power_crossing(relative_bearing)

    notes = [res['note'], 'Navigate with particular caution (Rule 18(d)(ii)); being constrained by draught does not '
                          'relieve you of the steering rules (Rule 8(f)(iii)).']
    if target != 'cbd':
        notes.append('She must still avoid impeding you (Rule 18(d)(i)).')
    notes.append(CBD_CAVEAT)
    res['note'] = ' '.join(n for n in notes if n)
    return res


def _not_impede_cbd(own: str, relative_bearing: float | None) -> dict[str, Any]:
    """Power-driven, sailing or fishing vessel meeting a CBD (Rules 8(f) and 18(d))."""
    action = [
        'You must not impede her safe passage (Rule 18(d)(i)): act early to leave her enough sea room (Rule 8(f)(i)). '
        'The duty continues if risk of collision develops (Rule 8(f)(ii)).',
    ]
    if own != 'power':
        action.append('Once there is risk of collision she keeps out of your way (Rule 18(a)), '
                      'but have full regard to her likely action.')
    elif relative_bearing is None:
        action.append('Provide --relative-bearing (0-359° relative to own bow): the crossing and head-on rules also apply.')
    else:
        role = _power_crossing(relative_bearing)['own_role']
        if role == 'both-give-way':
            action.append('Head-on (Rule 14): alter course to STARBOARD so each vessel passes on the port side of the other.')
        elif role == 'give-way':
            action.append('She is on your starboard side: keep out of her way and avoid crossing ahead of her (Rule 15).')
        else:
            action.append('She is on your port side: she must give way (Rule 15) once there is risk of collision, '
                          'but your duty not to impede remains. Do not alter course to port (Rule 17(c)).')
    return {
        'rule': 'COLREGs Rule 18(d) (Vessel Constrained by Her Draught)',
        'own_role': 'not-impede',
        'action': ' '.join(action),
        'note': 'She remains bound by the steering rules (Rule 8(f)(iii)). ' + CBD_CAVEAT,
    }


def _not_in_sight(relative_bearing: float | None) -> dict[str, Any]:
    rb = None if relative_bearing is None else relative_bearing % 360.0
    forward = rb is not None and (rb < 90.0 or rb > 270.0)
    action = [
        'Proceed at a safe speed; if power-driven, have engines ready to manoeuvre. If you detect her by radar alone, '
        'determine whether a close-quarters situation or risk of collision exists and, if so, act in ample time.',
    ]
    if rb is None or forward:
        action.append('Forward of the beam: so far as possible, do not alter course to port (except for a vessel you are overtaking).')
    if rb is None or not forward:
        action.append('Abeam or abaft the beam: so far as possible, do not alter course towards her.')
    action.append(
        'Unless you have determined there is no risk of collision: if you hear her fog signal apparently forward of your beam, '
        'or cannot avoid a close-quarters situation with her forward of your beam, reduce to the minimum speed at which you can '
        'keep your course, take all way off if necessary, and navigate with extreme caution until the danger of collision is over.'
    )
    return {
        'rule': 'COLREGs Rule 19 (Restricted Visibility)',
        'own_role': 'no-stand-on',
        'action': ' '.join(action),
        'note': 'Applies only in or near restricted visibility while you cannot see her. Once she is in sight, omit --not-in-sight. '
                'The turn limits are Rule 19(d), written for radar-only detection; this tool applies them however she was detected.',
    }


def evaluate_encounter(
    own: str,
    target: str,
    relative_bearing: float | None = None,
    overtaking: bool = False,
    own_tack: str | None = None,
    target_tack: str | None = None,
    own_windward: bool | None = None,
    not_in_sight: bool = False,
) -> dict[str, Any]:
    if own not in HIERARCHY or target not in HIERARCHY:
        raise ValueError(f'Unknown vessel type; choose from {", ".join(HIERARCHY)}')

    if relative_bearing is not None and not math.isfinite(relative_bearing):
        raise ValueError('relative_bearing must be finite')

    # Rules 12-18 are for vessels in sight of one another (Rule 11), so this comes first.
    if not_in_sight:
        return _not_in_sight(relative_bearing)

    # Rule 13 overrides Rule 18 and all other steering rules when overtaking!
    if overtaking:
        return {
            'rule': 'COLREGs Rule 13 (Overtaking)',
            'own_role': 'give-way',
            'action': 'Keep well clear of the overtaken vessel on either side until finally past and clear. Rule 13 overrides Rule 18 and sailing rules.',
            'note': 'Overtaking applies when approaching from more than 22.5° abaft the target vessel\'s beam. When in doubt, assume you are overtaking.',
        }

    # Also Rule 13: a vessel closing from the astern sector is overtaking us, whatever the vessel types.
    if relative_bearing is not None and 112.5 < relative_bearing % 360.0 < 247.5:
        return {
            'rule': 'COLREGs Rule 13 (Being Overtaken)',
            'own_role': 'stand-on',
            'action': 'Target is assumed to be closing from astern (>22.5° abaft your beam): maintain course and speed (Rule 17), and take avoiding action if she fails to keep clear.',
            'note': 'If you are overtaking, or overtook this vessel and are not yet finally past and clear, pass --overtaking (Rule 13(d)).',
        }

    # A CBD is power-driven (Rule 3(h)): her constraint only asks others not to impede her (Rule 18(d)).
    if own == 'cbd' and target in ('cbd', 'power', 'sailing', 'fishing'):
        return _own_cbd(target, relative_bearing)
    if target == 'cbd' and own in ('power', 'sailing', 'fishing'):
        return _not_impede_cbd(own, relative_bearing)

    own_rank, own_label = HIERARCHY[own]
    tgt_rank, tgt_label = HIERARCHY[target]

    if own_rank != tgt_rank:
        if own_rank > tgt_rank:
            return {
                'rule': 'COLREGs Rule 18 (Responsibilities Between Vessels)',
                'own_role': 'give-way',
                'action': f'{own_label} must keep out of the way of {tgt_label} (early and substantial alteration of course/speed per Rule 8 & 16).',
                'note': 'If target is CBD, avoid impeding its safe passage (Rule 18(d)).',
            }
        return {
            'rule': 'COLREGs Rule 18 (Responsibilities Between Vessels)',
            'own_role': 'stand-on',
            'action': f'{own_label} maintains course and speed (Rule 17), while monitoring closely and taking avoiding action if the give-way vessel fails to act.',
            'note': 'Rule 2 & Rule 17(b) require action to avoid collision if the give-way vessel cannot avoid it alone.',
        }

    if own == 'sailing':
        if own_tack and target_tack and own_tack != target_tack:
            if own_tack == 'port':
                return {'rule': 'COLREGs Rule 12(a)(i)', 'own_role': 'give-way', 'action': 'Port-tack vessel keeps out of the way of starboard-tack vessel.', 'note': 'Wind on opposite sides.'}
            return {'rule': 'COLREGs Rule 12(a)(i)', 'own_role': 'stand-on', 'action': 'Starboard-tack vessel maintains course and speed while keeping sharp lookout.', 'note': 'Wind on opposite sides.'}
        if own_tack and target_tack and own_tack == target_tack and own_windward is not None:
            if own_windward:
                return {'rule': 'COLREGs Rule 12(a)(ii)', 'own_role': 'give-way', 'action': 'Windward vessel keeps out of the way of leeward vessel.', 'note': 'Both vessels on same tack.'}
            return {'rule': 'COLREGs Rule 12(a)(ii)', 'own_role': 'stand-on', 'action': 'Leeward vessel maintains course and speed while monitoring.', 'note': 'Both vessels on same tack.'}
        return {'rule': 'COLREGs Rule 12', 'own_role': 'unknown', 'action': 'Provide --own-tack, --target-tack (port/starboard) and --own-windward when on same tack.', 'note': 'Sailing vs. sailing requires tack geometry.'}

    if own == 'power' and relative_bearing is not None:
        return _power_crossing(relative_bearing)

    return {'rule': 'COLREGs Rule 2 & 8', 'own_role': 'precaution', 'action': 'Provide --relative-bearing (0-359° relative to own bow) to classify crossing/head-on geometry.', 'note': 'Equal priority vessels.'}


def main() -> None:
    p = argparse.ArgumentParser(description='Deterministic IMO COLREGs (1972) verifier.')
    p.add_argument('--own', choices=sorted(HIERARCHY), default='power')
    p.add_argument('--target', choices=sorted(HIERARCHY), default='power')
    p.add_argument('--relative-bearing', type=float, help='Bearing to target relative to own bow (0=dead ahead, 90=stbd beam, 270=port beam)')
    p.add_argument('--overtaking', action='store_true', help='True if ownship is overtaking target (>22.5° abaft target beam)')
    p.add_argument('--not-in-sight', action='store_true', help='Restricted visibility (Rule 19): only while you cannot see the other vessel; omit once she is in sight')
    p.add_argument('--own-tack', choices=('port', 'starboard'))
    p.add_argument('--target-tack', choices=('port', 'starboard'))
    p.add_argument('--own-windward', choices=('yes', 'no'))
    p.add_argument('--signal', choices=sorted(SIGNALS), help='Look up a COLREGs sound signal')
    p.add_argument('--json', action='store_true')
    args = p.parse_args()
    if args.relative_bearing is not None and not math.isfinite(args.relative_bearing):
        p.error('relative_bearing must be finite')

    if args.signal:
        out = {'signal': args.signal, **SIGNALS[args.signal]}
    else:
        windward = None if args.own_windward is None else (args.own_windward == 'yes')
        try:
            out = evaluate_encounter(args.own, args.target, args.relative_bearing, args.overtaking, args.own_tack, args.target_tack, windward, args.not_in_sight)
        except ValueError as e:
            p.error(str(e))

    if args.json:
        print(json.dumps(out, indent=2))
        return
    for k, v in out.items():
        print(f'{k}: {v}')


if __name__ == '__main__':
    main()
