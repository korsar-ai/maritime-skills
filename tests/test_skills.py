#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import http.client
import importlib.util
import io
import itertools
import json
import math
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / 'skills'


def load_module(rel_path: str, name: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


passage_brief = load_module('skills/adriatic-weather-passage/scripts/passage_brief.py', 'passage_brief')
colregs = load_module('skills/colregs-verifier/scripts/colregs.py', 'colregs')
anchorage = load_module('skills/anchorage-scope-swing/scripts/anchorage.py', 'anchorage')
cpa = load_module('skills/ais-cpa-tcpa/scripts/cpa.py', 'cpa')
nmea_debug = load_module('skills/nmea-signalk-debug/scripts/nmea_debug.py', 'nmea_debug')
horizon = load_module('skills/radar-thermal-horizon/scripts/horizon.py', 'horizon')
tide = load_module('skills/tide-rule-of-twelfths/scripts/tide.py', 'tide')
dr = load_module('skills/dead-reckoning-fix/scripts/dr.py', 'dr')
fuel = load_module('skills/fuel-range-endurance/scripts/fuel.py', 'fuel')
dist_off = load_module('skills/distance-off-dip/scripts/dist_off.py', 'dist_off')

NAN, INF = float('nan'), float('inf')


class TestSkillMetadata(unittest.TestCase):
    def test_every_script_runs_help_and_name_matches_dir(self) -> None:
        for sdir in sorted(SKILLS_DIR.iterdir()):
            if not sdir.is_dir():
                continue
            for script in (sdir / 'scripts').glob('*.py'):
                r = subprocess.run([sys.executable, str(script), '--help'], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f'{script} --help failed: {r.stderr}')
            fm = (sdir / 'SKILL.md').read_text(encoding='utf-8').split('---\n', 2)[1]
            fields = {}
            for line in fm.splitlines():
                if ':' in line and not line.startswith((' ', '\t')):
                    k, v = line.split(':', 1)
                    fields[k.strip()] = v.strip()
            self.assertEqual(fields.get('name'), sdir.name)

    def test_dr_set_never_360(self) -> None:
        r = subprocess.run([sys.executable, str(ROOT / 'skills/dead-reckoning-fix/scripts/dr.py'), '--lat', '43.5', '--lon', '16.4',
                            '--course-deg', '0', '--speed-kt', '6', '--hours', '10', '--obs-lat', '44.55', '--obs-lon', '16.4', '--json'],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)['set_deg'], 0.0)

    def test_dist_off_tiny_angle_clean_error(self) -> None:
        d = load_module('skills/distance-off-dip/scripts/dist_off.py', 'dist_off_tiny')
        with self.assertRaises(ValueError):
            d.distance_off(1.0, 5e-324)
        r = subprocess.run([sys.executable, str(ROOT / 'skills/distance-off-dip/scripts/dist_off.py'), '--object-height-m', '1',
                            '--vertical-angle-deg', '5e-324'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn('Traceback', r.stderr)

    def test_all_skills_have_valid_frontmatter_and_scripts(self) -> None:
        skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
        self.assertGreaterEqual(len(skill_dirs), 6)
        for sdir in skill_dirs:
            md = sdir / 'SKILL.md'
            self.assertTrue(md.is_file(), f'Missing {md}')
            text = md.read_text(encoding='utf-8')
            self.assertTrue(text.startswith('---\n'), f'{md} missing YAML frontmatter start')
            parts = text.split('---\n', 2)
            self.assertEqual(len(parts), 3, f'{md} missing YAML frontmatter end')
            fm = parts[1]
            self.assertIn(f'name: {sdir.name}', fm)
            self.assertIn('description:', fm)
            scripts = list((sdir / 'scripts').glob('*.py'))
            self.assertGreaterEqual(len(scripts), 1, f'No Python script in {sdir}')
            for script in scripts:
                proc = subprocess.run([sys.executable, str(script), '--help'], capture_output=True, text=True, check=False)
                self.assertEqual(proc.returncode, 0, f'{script} --help failed: {proc.stderr}')


class TestAdriaticWeather(unittest.TestCase):
    def test_wind_classification(self) -> None:
        self.assertIn('Bora', passage_brief.classify_adriatic_wind(45, 28))
        self.assertTrue(passage_brief.classify_adriatic_wind(45, 38).startswith('GALE Bora'))
        self.assertIn('Jugo', passage_brief.classify_adriatic_wind(145, 22))
        self.assertIn('Maestral', passage_brief.classify_adriatic_wind(310, 14))
        self.assertIn('Lebić', passage_brief.classify_adriatic_wind(220, 18))

    def test_assess_and_summarize(self) -> None:
        weather = {
            'hourly': {
                'wind_speed_10m': [10.0, 26.0, 14.0],
                'wind_gusts_10m': [14.0, 38.0, 20.0],
                'wind_direction_10m': [30.0, 50.0, 60.0],
            }
        }
        marine = {'hourly': {'wave_height': [0.5, 1.8, 0.9], 'wave_period': [3.5, 5.2, 4.1]}}
        now = datetime(2026, 12, 22, 0, 0, tzinfo=timezone.utc)
        for data in (weather, marine):
            data['hourly'] = {'time': hour_stamps(now, 3), **data['hourly']}
        res = passage_brief.summarize_forecast('Split Channel', 43.5081, 16.4402, weather, marine, hours=2, now=now)
        self.assertEqual(res['verdict'], 'NO-GO')
        self.assertEqual(res['max_gust_kt'], 38.0)
        self.assertIn('GALE Bora', res['wind_regime'])
        self.assertEqual(res['live_chart_url'], 'https://map.korsar.ai/#10/43.5081/16.4402')

        v_go, _ = passage_brief.assess_passage(11.0, 14.0, 0.4)
        self.assertEqual(v_go, 'GO')
        v_caut, _ = passage_brief.assess_passage(19.0, 24.0, 1.3)
        self.assertEqual(v_caut, 'CAUTION')


class TestColregs(unittest.TestCase):
    def test_rule13_overrides_rule18(self) -> None:
        res = colregs.evaluate_encounter('sailing', 'power', overtaking=True)
        self.assertIn('Rule 13', res['rule'])
        self.assertEqual(res['own_role'], 'give-way')

    def test_rule18_hierarchy(self) -> None:
        res = colregs.evaluate_encounter('power', 'sailing')
        self.assertIn('Rule 18', res['rule'])
        self.assertEqual(res['own_role'], 'give-way')

        res2 = colregs.evaluate_encounter('ram', 'fishing')
        self.assertEqual(res2['own_role'], 'stand-on')

    def test_rule12_sailing(self) -> None:
        r_opp = colregs.evaluate_encounter('sailing', 'sailing', own_tack='port', target_tack='starboard')
        self.assertEqual(r_opp['own_role'], 'give-way')
        r_same = colregs.evaluate_encounter('sailing', 'sailing', own_tack='starboard', target_tack='starboard', own_windward=False)
        self.assertEqual(r_same['own_role'], 'stand-on')

    def test_being_overtaken_overrides_rule18_and_rule12(self) -> None:
        for own, target in itertools.product(colregs.HIERARCHY, repeat=2):
            for rb in (112.6, 180.0, 247.4, -180.0, 540.0):
                for tacks in (('port', 'starboard'), (None, None)):
                    res = colregs.evaluate_encounter(own, target, rb, False, *tacks)
                    self.assertEqual((res['rule'], res['own_role']),
                                     ('COLREGs Rule 13 (Being Overtaken)', 'stand-on'), (own, target, rb))

    def test_being_overtaken_states_its_assumption(self) -> None:
        res = colregs.evaluate_encounter('power', 'sailing', relative_bearing=180.0)
        self.assertIn('assumed to be closing from astern', res['action'])
        self.assertIn('not yet finally past and clear, pass --overtaking (Rule 13(d))', res['note'])

    def test_overtaking_flag_wins_over_astern_bearing(self) -> None:
        # Rule 13(d): after overtaking, the other vessel can bear astern before we are past and clear
        for own, target in itertools.product(colregs.HIERARCHY, repeat=2):
            res = colregs.evaluate_encounter(own, target, relative_bearing=180.0, overtaking=True)
            self.assertEqual((res['rule'], res['own_role']), ('COLREGs Rule 13 (Overtaking)', 'give-way'))

    def test_astern_sector_edges_are_not_being_overtaken(self) -> None:
        # exactly 22.5 degrees abaft the beam is not "more than", so the other rules still apply
        for rb in (112.5, 247.5):
            res = colregs.evaluate_encounter('power', 'sailing', relative_bearing=rb)
            self.assertEqual((res['rule'], res['own_role']),
                             ('COLREGs Rule 18 (Responsibilities Between Vessels)', 'give-way'))
            res = colregs.evaluate_encounter('sailing', 'sailing', rb, False, 'port', 'starboard')
            self.assertEqual((res['rule'], res['own_role']), ('COLREGs Rule 12(a)(i)', 'give-way'))
            res = colregs.evaluate_encounter('power', 'power', relative_bearing=rb)
            self.assertIn('Rule 15', res['rule'])

    def test_rule14_and_15_power(self) -> None:
        self.assertEqual(colregs.evaluate_encounter('power', 'power', relative_bearing=2.0)['own_role'], 'both-give-way')
        self.assertEqual(colregs.evaluate_encounter('power', 'power', relative_bearing=45.0)['own_role'], 'give-way')
        self.assertEqual(colregs.evaluate_encounter('power', 'power', relative_bearing=315.0)['own_role'], 'stand-on')
        self.assertIn('Rule 13', colregs.evaluate_encounter('power', 'power', relative_bearing=180.0)['rule'])


class TestColregsNotInSight(unittest.TestCase):
    """Rule 19: vessels not in sight of one another have no stand-on or give-way vessel."""

    PORT = 'do not alter course to port'
    TOWARDS = 'do not alter course towards her'
    BEARINGS = (None, 0.0, 45.0, 89.9, 90.0, 180.0, 270.0, 270.1, 315.0, -45.0, -90.0, 675.0)

    def check(self, res: dict, rb: float | None) -> None:
        self.assertEqual(res['rule'], 'COLREGs Rule 19 (Restricted Visibility)')
        self.assertEqual(res['own_role'], 'no-stand-on')
        forward = rb is not None and (rb % 360.0 < 90.0 or rb % 360.0 > 270.0)
        self.assertEqual(self.PORT in res['action'], rb is None or forward, rb)
        self.assertEqual(self.TOWARDS in res['action'], rb is None or not forward, rb)
        if rb is None or forward:
            self.assertIn('except for a vessel you are overtaking', res['action'])
        for required in ('safe speed', 'fog signal apparently forward of your beam', 'extreme caution',
                         'Unless you have determined there is no risk of collision'):
            self.assertIn(required, res['action'])
        self.assertNotIn('short blast', res['action'] + res['note'])

    def test_every_input_gets_rule19(self) -> None:
        tacks = [(None, None, None), ('port', 'starboard', None), ('starboard', 'port', None),
                 ('port', 'port', True), ('port', 'port', False)]
        for own, target in itertools.product(colregs.HIERARCHY, repeat=2):
            for rb in self.BEARINGS:
                for overtaking, t in itertools.product((False, True), tacks):
                    self.check(colregs.evaluate_encounter(own, target, rb, overtaking, *t, not_in_sight=True), rb)

    def test_advice_follows_the_beam_at_every_tenth_of_a_degree(self) -> None:
        for own, target in itertools.product(colregs.HIERARCHY, repeat=2):
            for tenths in range(3600):
                rb = tenths / 10
                self.check(colregs.evaluate_encounter(own, target, rb, not_in_sight=True), rb)

    def test_non_finite_bearing_gets_no_verdict(self) -> None:
        for value in (NAN, INF, -INF):
            with self.assertRaises(ValueError):
                colregs.evaluate_encounter('power', 'power', value, not_in_sight=True)

    def test_cli(self) -> None:
        script = 'skills/colregs-verifier/scripts/colregs.py'
        r = run_script([script, '--relative-bearing', '315', '--not-in-sight', '--json'])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.check(json.loads(r.stdout), 315.0)
        r = run_script([script, '--relative-bearing', 'nan', '--not-in-sight'])
        self.assertEqual((r.returncode, r.stdout), (2, ''))
        r = run_script([script, '--signal', '1-short', '--not-in-sight', '--json'])
        self.assertEqual(json.loads(r.stdout)['signal'], '1-short')


class TestColregsConstrainedByDraught(unittest.TestCase):
    """A draught-constrained (CBD) vessel is power-driven (Rule 3(h)); others avoid impeding her (Rule 18(d))."""

    def roles(self, own: str, bearing: float | None, other_bearing: float | None) -> tuple[str, str]:
        return (colregs.evaluate_encounter('cbd', own, relative_bearing=bearing)['own_role'],
                colregs.evaluate_encounter(own, 'cbd', relative_bearing=other_bearing)['own_role'])

    def test_both_sides_of_an_encounter(self) -> None:
        cases = (
            ('power', 45, 315, ('give-way', 'not-impede')),
            ('power', 315, 45, ('stand-on', 'not-impede')),
            ('power', 0, 0, ('both-give-way', 'not-impede')),
            ('power', None, None, ('precaution', 'not-impede')),
            ('sailing', 45, 315, ('give-way', 'not-impede')),
            ('fishing', None, None, ('give-way', 'not-impede')),
            ('cbd', 0, 0, ('both-give-way', 'both-give-way')),
            ('cbd', 45, 315, ('give-way', 'stand-on')),
            ('cbd', None, None, ('precaution', 'precaution')),
        )
        for other, bearing, other_bearing, roles in cases:
            with self.subTest(other=other, bearing=bearing):
                self.assertEqual(self.roles(other, bearing, other_bearing), roles)

    def test_edge_bearings(self) -> None:
        for rb, role in ((6, 'both-give-way'), (354, 'both-give-way'), (360, 'both-give-way'), (6.1, 'give-way'),
                         (112.5, 'give-way'), (405, 'give-way'), (247.5, 'stand-on'), (-45, 'stand-on')):
            res = colregs.evaluate_encounter('cbd', 'power', relative_bearing=rb)
            self.assertEqual(res['own_role'], role, rb)

    def test_power_advice_follows_the_bearing(self) -> None:
        def action(rb: float | None) -> str:
            return colregs.evaluate_encounter('power', 'cbd', relative_bearing=rb)['action']

        self.assertIn('alter course to STARBOARD', action(0))
        self.assertIn('on your starboard side: keep out of her way', action(45))
        self.assertIn('avoid crossing ahead', action(45))
        self.assertIn('on your port side: she must give way (Rule 15)', action(315))
        self.assertIn('Do not alter course to port', action(315))
        self.assertIn('Provide --relative-bearing', action(None))
        for rb in (None, 0, 45, 315):
            self.assertIn('must not impede', action(rb))
            self.assertNotIn('must keep out of the way', action(rb))

    def test_sail_and_fishing_advice(self) -> None:
        for own in ('sailing', 'fishing'):
            res = colregs.evaluate_encounter(own, 'cbd')
            self.assertNotIn('must keep out of the way', res['action'])
            for text in ('must not impede', 'she keeps out of your way (Rule 18(a))', 'likely action'):
                self.assertIn(text, res['action'])

    def test_notes(self) -> None:
        for other in ('power', 'sailing', 'fishing'):
            for res in (colregs.evaluate_encounter('cbd', other, relative_bearing=45),
                        colregs.evaluate_encounter(other, 'cbd', relative_bearing=315)):
                for text in ('Rule 28', 'Rules 9 and 10'):
                    self.assertIn(text, res['note'])
            own = colregs.evaluate_encounter('cbd', other, relative_bearing=45)['note']
            self.assertIn('particular caution (Rule 18(d)(ii))', own)
            self.assertIn('She must still avoid impeding you', own)

    def test_earlier_rules_still_apply_first(self) -> None:
        for own, target in (('cbd', 'power'), ('power', 'cbd'), ('cbd', 'sailing'), ('sailing', 'cbd')):
            res = colregs.evaluate_encounter(own, target, 45, not_in_sight=True)
            self.assertEqual(res['own_role'], 'no-stand-on')
            self.assertEqual(colregs.evaluate_encounter(own, target, 45, overtaking=True)['own_role'], 'give-way')
            self.assertEqual(colregs.evaluate_encounter(own, target, 180)['own_role'], 'stand-on')

    def test_higher_and_unmodelled_types_are_unchanged(self) -> None:
        for other, cbd_role, other_role in (('nuc', 'give-way', 'stand-on'), ('ram', 'give-way', 'stand-on'),
                                            ('seaplane', 'stand-on', 'give-way'), ('wig', 'stand-on', 'give-way')):
            self.assertEqual(self.roles(other, 45, 315), (cbd_role, other_role), other)

    def test_cli(self) -> None:
        r = run_script(['skills/colregs-verifier/scripts/colregs.py', '--own', 'power', '--target', 'cbd',
                        '--relative-bearing', '315', '--json'])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)['own_role'], 'not-impede')


class TestAnchorage(unittest.TestCase):
    def test_scope_and_clearance(self) -> None:
        safe = anchorage.calculate_anchorage(depth_m=6.0, bow_height_m=1.2, tide_rise_m=0.3, loa_m=12.0, wind_kt=12.0, rode='chain', bottom='sand', hazard_dist_m=80.0)
        self.assertEqual(safe['status'], 'SAFE')
        self.assertEqual(safe['vertical_drop_m'], 7.5)
        self.assertEqual(safe['recommended_scope_ratio'], 4.0)
        self.assertEqual(safe['recommended_rode_m'], 30.0)
        self.assertGreater(safe['hazard_clearance_m'], 35.0)

        unsafe = anchorage.calculate_anchorage(depth_m=8.0, bow_height_m=1.5, tide_rise_m=0.5, loa_m=13.0, wind_kt=28.0, rode='chain', bottom='weed', hazard_dist_m=60.0)
        self.assertEqual(unsafe['status'], 'UNSAFE')
        self.assertLess(unsafe['hazard_clearance_m'], 5.0)

    def test_safe_only_with_checked_clearance(self) -> None:
        # Every bottom, both rodes, each wind band, and hazard distances on both sides of the margins (or none).
        for bottom in anchorage.BOTTOM_FACTOR:
            for rode in ('chain', 'mixed'):
                for wind in (0.0, 15.0, 25.0, 35.0, 60.0):
                    swing = anchorage.calculate_anchorage(7.0, 1.2, 0.4, 12.0, wind, rode, bottom)['swing_radius_m']
                    for margin in (None, -swing, 0.0, 4.9, 5.0, 14.9, 15.0, 500.0):
                        dist = None if margin is None else round(swing + margin, 1)
                        res = anchorage.calculate_anchorage(7.0, 1.2, 0.4, 12.0, wind, rode, bottom, dist)
                        with self.subTest(bottom=bottom, rode=rode, wind=wind, dist=dist):
                            if dist is None:
                                expected = 'CAUTION'
                                self.assertIn('not checked', res['note'])
                                self.assertIsNone(res['hazard_clearance_m'])
                            else:
                                clearance = res['hazard_clearance_m']
                                poor_holding = bottom in ('weed', 'rock')
                                expected = ('UNSAFE' if clearance < 5.0 else
                                            'CAUTION' if clearance < 15.0 or poor_holding else 'SAFE')
                                self.assertNotIn('note', res)
                            self.assertEqual(res['status'], expected)

    def test_swing_radius_uses_low_water(self) -> None:
        # 3 m at low water, 4 m rise: 32.8 m of rode reaches sqrt(32.8^2 - 4.2^2) = 32.5 m before the tide rises.
        res = anchorage.calculate_anchorage(3.0, 1.2, 4.0, 12.0, 10.0, hazard_dist_m=59.0)
        self.assertEqual((res['swing_radius_m'], res['horizontal_rode_m'], res['hazard_clearance_m'], res['status']),
                         (44.5, 32.5, 14.5, 'CAUTION'))
        self.assertEqual((res['vertical_drop_m'], res['recommended_rode_m']), (8.2, 32.8))

        cmd = [sys.executable, str(ROOT / 'skills/anchorage-scope-swing/scripts/anchorage.py'),
               '--depth-m', '3', '--tide-rise-m', '4', '--loa-m', '12', '--wind-kt', '10', '--hazard-dist-m', '49']
        text = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
        self.assertIn('Status:          UNSAFE\n', text)
        self.assertIn('Swing radius:    44.5 m', text)
        data = json.loads(subprocess.run([*cmd, '--json'], capture_output=True, text=True, check=True).stdout)
        self.assertEqual((data['status'], data['hazard_clearance_m']), ('UNSAFE', 4.5))

    def test_swing_radius_covers_every_tide_level_above_low_water(self) -> None:
        for depth, bow, rise, wind, rode, bottom in itertools.product(
                (0.5, 3.0, 12.0), (-1.0, 0.0, 1.2), (-2.0, 0.0, 0.4, 4.0, 15.0), (0.0, 20.0, 40.0),
                ('chain', 'mixed'), anchorage.BOTTOM_FACTOR):
            res = anchorage.calculate_anchorage(depth, bow, rise, 12.0, wind, rode, bottom)
            for step in range(11):
                drop = depth + max(bow, 0.0) + max(rise, 0.0) * step / 10
                reach = math.sqrt(res['recommended_rode_m'] ** 2 - drop ** 2) + 12.0
                with self.subTest(depth=depth, bow=bow, rise=rise, wind=wind, rode=rode, bottom=bottom, step=step):
                    self.assertLessEqual(reach, res['swing_radius_m'] + 0.05 + 1e-9)

    def test_cli_says_when_clearance_was_not_checked(self) -> None:
        cmd = [sys.executable, str(ROOT / 'skills/anchorage-scope-swing/scripts/anchorage.py'),
               '--depth-m', '7', '--loa-m', '12', '--wind-kt', '60']

        def run(*extra: str) -> str:
            return subprocess.run([*cmd, *extra], capture_output=True, text=True, check=True).stdout

        note = 'Swing clearance not checked: pass --hazard-dist-m.'
        text = run()
        self.assertIn('Status:          CAUTION\n', text)
        self.assertIn(f'Note:            {note}\n', text)
        res = json.loads(run('--json'))
        self.assertEqual((res['status'], res['note']), ('CAUTION', note))
        self.assertNotIn('Note:', run('--hazard-dist-m', '500'))
        self.assertNotIn('note', json.loads(run('--hazard-dist-m', '0', '--json')))


class TestCpaTcpa(unittest.TestCase):
    def test_head_on_collision_critical(self) -> None:
        # Target 2 NM due north moving south at 10 kt, ownship moving north at 10 kt -> CPA 0 NM, TCPA 6 min
        res = cpa.compute_cpa_tcpa(43.5, 16.4, 10.0, 0.0, 43.5 + 2.0 / 60.0, 16.4, 10.0, 180.0)
        self.assertEqual(res['risk'], 'CRITICAL')
        self.assertTrue(res['closing'])
        self.assertAlmostEqual(res['cpa_nm'], 0.0, places=2)
        self.assertAlmostEqual(res['tcpa_min'], 6.0, places=1)

    def test_opening_target_clear(self) -> None:
        res = cpa.compute_cpa_tcpa(43.5, 16.4, 10.0, 180.0, 43.5 + 2.0 / 60.0, 16.4, 10.0, 0.0)
        self.assertEqual(res['risk'], 'CLEAR')
        self.assertFalse(res['closing'])


class TestNmeaSignalK(unittest.TestCase):
    def test_rmc_checksum_and_decode(self) -> None:
        body = 'GPRMC,123519,A,4330.486,N,01626.412,E,007.4,142.0,171226,003.1,E'
        cs = nmea_debug.nmea_checksum(body)
        good = nmea_debug.parse_nmea0183(f'${body}*{cs}')
        self.assertTrue(good['checksum_valid'])
        self.assertEqual(good['type'], 'RMC')
        self.assertAlmostEqual(good['decoded']['lat'], 43.5081, places=3)
        self.assertAlmostEqual(good['decoded']['lon'], 16.4402, places=3)
        self.assertAlmostEqual(good['decoded']['sog_kt'], 7.4, places=1)

        bad = nmea_debug.parse_nmea0183(f'${body}*00')
        self.assertFalse(bad['checksum_valid'])

    def test_cli_pgn_lookup(self) -> None:
        script = ROOT / 'skills/nmea-signalk-debug/scripts/nmea_debug.py'
        proc = subprocess.run([sys.executable, str(script), '--pgn', '130306'], capture_output=True, text=True, check=True)
        data = json.loads(proc.stdout)
        self.assertEqual(data['name'], 'Wind Data')
        self.assertIn('environment.wind', data['signalk'])

    def test_mwv_signalk_paths_follow_the_wind_reference(self) -> None:
        apparent = ['environment.wind.angleApparent', 'environment.wind.speedApparent']
        true = ['environment.wind.angleTrueWater', 'environment.wind.speedTrue']
        cases = {'R': ('relative/apparent', apparent), 'T': ('theoretical/true', true), '': ('unknown', [])}
        for (ref, (label, paths)), status in itertools.product(cases.items(), ('A', 'V')):
            with self.subTest(reference=ref, status=status):
                body = f'WIMWV,045.0,{ref},12.5,N,{status}'
                res = nmea_debug.parse_nmea0183(f'${body}*{nmea_debug.nmea_checksum(body)}')
                decoded = res['decoded']
                self.assertEqual((decoded['reference'], decoded['signalk']), (label, paths))
                self.assertEqual(decoded['valid'], status == 'A')
                bad = nmea_debug.parse_nmea0183(f'${body}*ZZ')
                self.assertFalse(bad['checksum_valid'])
                self.assertEqual(bad['decoded'], decoded)

    def test_pgn_130306_names_the_paths_of_each_wind_reference(self) -> None:
        self.assertEqual(nmea_debug.PGNS[130306]['signalk'], (
            'by Reference, under environment.wind: Apparent = speedApparent / angleApparent; '
            'True (boat referenced) = speedTrue / angleTrueWater; '
            'True (ground referenced to North) = speedOverGround / directionTrue; '
            'Magnetic = directionMagnetic; True (water referenced) = no mapping'))


class TestHorizon(unittest.TestCase):
    def test_optical_and_radar_horizon(self) -> None:
        # 4 m mast -> 0 m waterline target: optical = 2.075 * 2 = 4.15 NM, radar = 2.230 * 2 = 4.46 NM
        res = horizon.compute_horizon(4.0, 0.0)
        self.assertEqual(res['optical_thermal_horizon_nm'], 4.15)
        self.assertEqual(res['radar_vhf_horizon_nm'], 4.46)
        self.assertGreater(res['radar_vhf_horizon_nm'], res['optical_thermal_horizon_nm'])


class TestTideRuleOfTwelfths(unittest.TestCase):
    def test_known_answers(self) -> None:
        self.assertEqual(tide.tide_height(0.5, 3.5, 6, 3, True)['height_m'], 2.0)
        self.assertEqual(tide.tide_height(0.5, 3.5, 6, 1, True)['height_m'], 0.75)
        self.assertEqual(tide.tide_height(0.5, 3.5, 6, 3, False)['height_m'], 2.0)
        self.assertEqual(tide.tide_height(0.5, 3.5, 6, 0, False)['height_m'], 3.5)
        self.assertEqual(tide.tide_height(0.5, 3.5, 6, 6, True)['height_m'], 3.5)
        self.assertAlmostEqual(tide.tide_height(0.0, 12.0, 6, 1.5, True)['height_m'], 2.0)  # 2/12 of 12 m
        self.assertEqual(tide.tide_height(0.0, 12.0, 12, 6, True)['fraction_of_range'], 0.5)  # scaled duration

    def test_invalid(self) -> None:
        for args in [(0, 3, 6, -1, True), (0, 3, 6, 7, True), (3, 0, 6, 1, True), (0, 3, 0, 0, True),
                     (0, 3, 6, NAN, True), (0, INF, 6, 1, True)]:
            with self.assertRaises(ValueError):
                tide.tide_height(*args)


class TestDeadReckoning(unittest.TestCase):
    def test_north_60nm_is_one_degree(self) -> None:
        res = dr.dead_reckon(43.0, 16.0, 0, 6, 10)
        self.assertAlmostEqual(res['dr_lat'], 44.0, places=3)
        self.assertAlmostEqual(res['dr_lon'], 16.0, places=5)

    def test_east_on_parallel(self) -> None:
        lat, lon = dr.rhumb_destination(60.0, 0.0, 90, 60)
        self.assertAlmostEqual(lat, 60.0, places=5)
        self.assertAlmostEqual(lon, 2.0, places=3)  # 60 NM / cos(60) = 120' = 2 deg

    def test_set_and_drift(self) -> None:
        res = dr.dead_reckon(43.0, 16.0, 0, 6, 10, 44.0, 16.0 + 0.5 / 60 / math.cos(math.radians(44.0)))
        self.assertAlmostEqual(res['set_deg'], 90.0, delta=0.2)
        self.assertAlmostEqual(res['offset_nm'], 0.5, delta=0.01)
        self.assertAlmostEqual(res['drift_kt'], 0.05, delta=0.002)

    def test_round_trip_and_wrap(self) -> None:
        lat, lon = dr.rhumb_destination(10.0, 179.5, 80, 120)
        self.assertTrue(-180 <= lon <= 180)
        brg, dist = dr.rhumb_inverse(10.0, 179.5, lat, lon)
        self.assertAlmostEqual(dist, 120, delta=0.01)
        self.assertAlmostEqual(brg, 80, delta=0.01)

    def test_invalid(self) -> None:
        for args in [(43, 16, 0, -1, 1), (43, 16, 0, 5, -1), (43, 16, NAN, 5, 1), (95, 16, 0, 5, 1), (43, 16, 0, INF, 1),
                     (89.9, 16, 0, 60, 1)]:
            with self.assertRaises(ValueError, msg=str(args)):
                dr.dead_reckon(*args)
        with self.assertRaises(ValueError):
            dr.dead_reckon(43, 16, 0, 5, 1, obs_lat=43.1)
        with self.assertRaises(ValueError):
            dr.dead_reckon(43, 16, 0, 5, 0, 43.1, 16.0)


class TestFuelRange(unittest.TestCase):
    def test_known_answers(self) -> None:
        res = fuel.fuel_plan(100, 10, 6)
        self.assertEqual(res['range_total_nm'], 60.0)
        self.assertEqual(res['range_usable_nm'], 40.0)
        self.assertEqual(res['endurance_total_h'], 10.0)
        self.assertEqual(res['consumption_per_nm'], 1.6667)
        self.assertAlmostEqual(fuel.fuel_plan(10, 1, 5, 'usgal')['fuel_litres'], 37.854, places=3)
        self.assertEqual(fuel.fuel_plan(100, 10, 0)['range_total_nm'], 0.0)
        self.assertIsNone(fuel.fuel_plan(100, 10, 0)['consumption_per_nm'])

    def test_invalid(self) -> None:
        for args in [(100, 0, 6), (100, -1, 6), (-1, 10, 6), (100, 10, -1), (NAN, 10, 6), (100, INF, 6)]:
            with self.assertRaises(ValueError):
                fuel.fuel_plan(*args)
        with self.assertRaises(ValueError):
            fuel.fuel_plan(100, 10, 6, reserve_fraction=1.0)
        with self.assertRaises(ValueError):
            fuel.fuel_plan(100, 10, 6, unit='bbl')


class TestFiniteOutputs(unittest.TestCase):
    def test_extreme_finite_inputs_rejected(self) -> None:
        for args in [(1e300, 1e-300, 6), (1e308, 1, 6, 'impgal'), (100, 10, 1e-320)]:
            with self.assertRaises(ValueError, msg=str(args)):
                fuel.fuel_plan(*args)
        with self.assertRaises(ValueError):
            dist_off.distance_off(1e308, 1e-300)
        with self.assertRaises(ValueError):
            tide.tide_height(-1e308, 1e308, 6, 3, True)

    def test_cli_never_prints_infinity(self) -> None:
        proc = subprocess.run([sys.executable, str(SKILLS_DIR / 'fuel-range-endurance/scripts/fuel.py'), '--fuel', '1e300',
                               '--burn-per-h', '1e-300', '--speed-kt', '6', '--json'], capture_output=True, text=True, check=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn('Infinity', proc.stdout)

    def test_dr_long_track_set_drift_rejected(self) -> None:
        with self.assertRaises(ValueError):
            dr.dead_reckon(-77.11, 169.10, -634.37, 2909.4, 1, -70.0, 10.0)
        # without an observed fix the long track is still computed
        self.assertTrue(-180 <= dr.dead_reckon(0, 0, 90, 10800, 1)['dr_lon'] <= 180)


class TestDistanceOffDip(unittest.TestCase):
    def test_known_answers(self) -> None:
        self.assertAlmostEqual(dist_off.dip_arcmin(4), 3.52)
        self.assertEqual(dist_off.dip_arcmin(0), 0.0)
        # 45 degrees: distance equals height
        self.assertAlmostEqual(dist_off.distance_off(1852, 45), 1.0, places=6)
        self.assertAlmostEqual(dist_off.compute(30, 1.0, 4)['distance_off_nm'], 0.928, places=3)

    def test_invalid(self) -> None:
        for fn, args in [(dist_off.dip_arcmin, (-1,)), (dist_off.dip_arcmin, (NAN,)), (dist_off.distance_off, (0, 5)),
                         (dist_off.distance_off, (30, 0)), (dist_off.distance_off, (30, 90)), (dist_off.distance_off, (30, INF))]:
            with self.assertRaises(ValueError):
                fn(*args)


class TestJsonCli(unittest.TestCase):
    def test_new_skills_emit_valid_json(self) -> None:
        cmds = [
            ['tide-rule-of-twelfths/scripts/tide.py', '--low-water-m', '0.5', '--high-water-m', '3.5', '--elapsed-h', '3'],
            ['dead-reckoning-fix/scripts/dr.py', '--lat', '43', '--lon', '16', '--course-deg', '0', '--speed-kt', '6', '--hours', '10'],
            ['fuel-range-endurance/scripts/fuel.py', '--fuel', '100', '--burn-per-h', '10', '--speed-kt', '6'],
            ['distance-off-dip/scripts/dist_off.py', '--object-height-m', '30', '--vertical-angle-deg', '1'],
        ]
        for c in cmds:
            proc = subprocess.run([sys.executable, str(SKILLS_DIR / c[0]), *c[1:], '--json'], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIsInstance(json.loads(proc.stdout), dict)
        bad = subprocess.run([sys.executable, str(SKILLS_DIR / cmds[2][0]), '--fuel', '1', '--burn-per-h', '0', '--speed-kt', '5'],
                             capture_output=True, text=True, check=False)
        self.assertNotEqual(bad.returncode, 0)


def documented_commands():
    """Every documented command: `python3 skills/...` in README.md, `python3 scripts/...` in each SKILL.md.

    Yields (file name, argv after `python3`, the `text` block that directly follows the bash block or None).
    """
    for doc in [ROOT / 'README.md', *sorted(SKILLS_DIR.glob('*/SKILL.md'))]:
        text = doc.read_text(encoding='utf-8')
        prefix = 'python3 skills/' if doc.name == 'README.md' else 'python3 scripts/'
        for m in re.finditer(r'^```bash\n(.*?)^```\n(?:```text\n(.*?)^```\n)?', text, re.M | re.S):
            for line in m.group(1).replace('\\\n', ' ').splitlines():
                if line.startswith(prefix):
                    yield doc.relative_to(ROOT).as_posix(), shlex.split(line, comments=True)[1:], m.group(2)


def run_script(argv, cwd=ROOT):
    return subprocess.run([sys.executable, *argv], capture_output=True, text=True, cwd=cwd, check=False)


def hour_stamps(first, n):
    return [(first + timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M') for i in range(n)]


def forecast(n=123, **override):
    """A calm, complete stubbed Open-Meteo payload (serves as both the wind and the marine response)."""
    values = {'wind_speed_10m': 8.0, 'wind_gusts_10m': 12.0, 'wind_direction_10m': 310.0, 'wave_height': 0.4, 'wave_period': 3.5}
    first = datetime.now(timezone.utc) - timedelta(hours=1)
    return {'hourly': {'time': hour_stamps(first.replace(minute=0), n), **{k: [v] * n for k, v in values.items()}, **override}}


def run_weather(argv, payload, script=SKILLS_DIR / 'adriatic-weather-passage/scripts/passage_brief.py'):
    """Run the weather CLI in-process with the network stubbed; return (exit code, stdout, stderr, requested URLs)."""
    urls, code = [], 0
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def urlopen(req, *a, **k):
        urls.append(req.full_url)
        return io.BytesIO(body)

    path = str(script)
    with mock.patch('urllib.request.urlopen', side_effect=urlopen), mock.patch.object(sys, 'argv', [path, *argv]), \
            contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
        try:
            runpy.run_path(path, run_name='__main__')
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue(), urls


class TestDocumentedCommands(unittest.TestCase):
    """README commands run from the repository root; SKILL.md commands run from a lone copy of their skill folder."""

    WEATHER = 'passage_brief.py'

    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.alone = {}
        for sdir in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
            # one parent per skill, so that no sibling skill is reachable by a relative path
            cls.alone[sdir.name] = Path(tmp.name) / f'only-{sdir.name}' / sdir.name
            shutil.copytree(sdir, cls.alone[sdir.name], ignore=shutil.ignore_patterns('__pycache__'))

    def cwd_for(self, doc: str) -> Path:
        return ROOT if doc == 'README.md' else self.alone[Path(doc).parent.name]

    def test_every_documented_command_is_found(self) -> None:
        docs = [ROOT / 'README.md', *SKILLS_DIR.glob('*/SKILL.md')]
        mentioned = sum(len(re.findall(r'^\s*python3 (?:skills|scripts)/', d.read_text(encoding='utf-8'), re.M)) for d in docs)
        found = list(documented_commands())
        self.assertEqual(len(found), mentioned)
        self.assertGreaterEqual(len(found), 19)
        self.assertEqual({doc for doc, _, _ in found}, {d.relative_to(ROOT).as_posix() for d in docs})

    def test_skill_md_paths_are_relative_to_the_skill(self) -> None:
        for name in self.alone:
            with self.subTest(name):
                text = (SKILLS_DIR / name / 'SKILL.md').read_text(encoding='utf-8')
                self.assertNotIn('skills/', text)
                commands = re.findall(r'^\s*(python\S* \S+)', text, re.M)
                self.assertTrue(commands)
                self.assertTrue(all(c.startswith('python3 scripts/') for c in commands), commands)
                self.assertIn("Paths are relative to this skill's folder", text)

    def test_offline_commands_succeed(self) -> None:
        nmea = 0
        for doc, argv, _ in documented_commands():
            if argv[0].endswith(self.WEATHER):
                continue
            with self.subTest(doc=doc, argv=argv):
                r = run_script(argv, self.cwd_for(doc))
                self.assertEqual(r.returncode, 0, r.stderr)
                if '--nmea' in argv:
                    nmea += 1
                    self.assertTrue(json.loads(r.stdout)['checksum_valid'])
        self.assertGreaterEqual(nmea, 1)

    def test_weather_commands_parse_without_network(self) -> None:
        ran = 0
        for doc, argv, _ in documented_commands():
            if not argv[0].endswith(self.WEATHER):
                continue
            with self.subTest(doc=doc, argv=argv):
                script = self.cwd_for(doc) / argv[0]
                self.assertTrue(script.is_file(), script)
                code, out, err, _ = run_weather(argv[1:], forecast(), script)
                self.assertEqual(code, 0, err)
                self.assertIn('map.korsar.ai', out)
                ran += 1
        self.assertGreaterEqual(ran, 1)

    def test_printed_example_outputs_match(self) -> None:
        compared = 0
        for doc, argv, expected in documented_commands():
            if expected is None or argv[0].endswith(self.WEATHER):
                continue
            with self.subTest(doc=doc, argv=argv):
                self.assertEqual(run_script(argv).stdout, expected)
                compared += 1
        self.assertGreaterEqual(compared, 3)


class TestReadmeInstall(unittest.TestCase):
    def test_manual_install_on_a_fresh_home(self) -> None:
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        blocks = [b for b in re.findall(r'^```bash\n(.*?)^```\n', readme, re.M | re.S) if 'git clone' in b]
        self.assertEqual(len(blocks), 1)
        # the clone is replaced by a local copy, so the test needs no network
        script, clones = re.subn(r'^git clone .*$', ':', blocks[0], flags=re.M)
        self.assertEqual(clones, 1)
        names = sorted(p.name for p in SKILLS_DIR.iterdir() if p.is_dir())
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'home'
            home.mkdir()
            shutil.copytree(SKILLS_DIR, Path(tmp) / 'maritime-skills/skills', ignore=shutil.ignore_patterns('__pycache__'))
            for attempt in ('fresh', 'again'):
                with self.subTest(attempt):
                    r = subprocess.run(['bash', '-e', '-c', script], cwd=tmp, env={**os.environ, 'HOME': str(home)},
                                       capture_output=True, text=True, check=False)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    for dest in ('.claude/skills', '.agents/skills'):
                        self.assertEqual(sorted(p.name for p in (home / dest).iterdir()), names)
                        self.assertTrue(all((home / dest / n / 'SKILL.md').is_file() for n in names))


class TestPluginManifest(unittest.TestCase):
    """The repository is a Claude Code plugin marketplace offering itself as one plugin."""

    def load(self, name: str) -> dict:
        return json.loads((ROOT / '.claude-plugin' / name).read_text(encoding='utf-8'))

    def assert_text(self, value) -> None:
        self.assertIsInstance(value, str)
        self.assertTrue(value.strip())

    def test_manifests(self) -> None:
        market, plugin = self.load('marketplace.json'), self.load('plugin.json')
        self.assertEqual(len(market['plugins']), 1)
        entry = market['plugins'][0]
        self.assertEqual((entry['name'], entry['source']), (plugin['name'], './'))
        # a string where an object is expected still installs, but `claude plugin validate` rejects it
        for owner in (market['owner'], plugin['author']):
            self.assertIsInstance(owner, dict)
            self.assert_text(owner['name'])
        for value in (market['name'], market['description'], entry['description'],
                      *(plugin[k] for k in ('name', 'description', 'homepage', 'repository', 'license'))):
            self.assert_text(value)
        self.assertEqual(plugin['license'], 'MIT')
        # no version, so every commit is an update; no component paths, so skills/ is what gets loaded
        for manifest in (market, entry, plugin):
            for key in ('version', 'skills', 'commands', 'agents', 'hooks', 'mcpServers', 'lspServers', 'outputStyles'):
                self.assertNotIn(key, manifest)
        for extra in ('commands', 'agents', 'hooks', '.mcp.json', '.lsp.json', 'output-styles', 'settings.json', 'SKILL.md'):
            self.assertFalse((ROOT / extra).exists(), extra)

    def test_readme_install_commands_match_the_manifests(self) -> None:
        market, plugin = self.load('marketplace.json'), self.load('plugin.json')
        slug = plugin['repository'].removeprefix('https://github.com/')
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        commands = [line for block in re.findall(r'^```bash\n(.*?)^```\n', readme, re.M | re.S)
                    for line in block.splitlines() if line.startswith('claude plugin ')]
        self.assertEqual(commands, [
            f'claude plugin install {plugin["name"]} --marketplace {slug}',
            f'claude plugin marketplace add {slug}',
            f'claude plugin install {plugin["name"]}@{market["name"]}',
            f'claude plugin marketplace update {market["name"]}',
            f'claude plugin update {plugin["name"]}@{market["name"]}',
        ])


class TestInvalidInputRejected(unittest.TestCase):
    ANCHORAGE = {'depth_m': 7.0, 'bow_height_m': 1.2, 'tide_rise_m': 0.4, 'loa_m': 12.0, 'wind_kt': 18.0, 'hazard_dist_m': 70.0}
    CPA = {'own_lat': 43.5, 'own_lon': 16.4, 'own_sog_kt': 8.0, 'own_cog_deg': 0.0,
           'tgt_lat': 43.53, 'tgt_lon': 16.4, 'tgt_sog_kt': 10.0, 'tgt_cog_deg': 180.0}

    def assert_clean_cli_error(self, *argv: str) -> None:
        r = run_script(argv)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(r.stdout, '')
        self.assertNotIn('Traceback', r.stderr)

    def test_dr_never_reports_the_pole(self) -> None:
        for lat in (89.999999, -89.999999, 89.999996, -89.999996):
            for obs in ((), (89.0, 0.0)):
                with self.subTest(lat=lat, obs=obs), self.assertRaises(ValueError):
                    dr.dead_reckon(lat, 0, 0, 0, 1, *obs)
        self.assertEqual(dr.dead_reckon(89.999994, 0, 0, 0, 0)['dr_lat'], 89.99999)
        self.assertLess(dr.dead_reckon(89.999999, 0, 180, 6, 1)['dr_lat'], 90)
        self.assert_clean_cli_error('skills/dead-reckoning-fix/scripts/dr.py', '--lat', '89.999999', '--lon', '0',
                                    '--course-deg', '0', '--speed-kt', '0', '--hours', '0')

    def test_dr_latitude_invariant_near_poles(self) -> None:
        # Exhaustive over 1e-7 deg steps within 2e-5 deg of both poles: a result is either rejected or short of the pole.
        for sign in (1, -1):
            for i in range(1, 201):
                try:
                    res = dr.dead_reckon(sign * (90 - i * 1e-7), 0, 0, 0, 0)
                except ValueError:
                    continue
                self.assertLess(abs(res['dr_lat']), 90)

    def test_anchorage(self) -> None:
        bad = [(k, v) for k in self.ANCHORAGE for v in (NAN, INF, -INF)]
        bad += [('depth_m', 0.0), ('depth_m', -7.0), ('depth_m', 1e200), ('depth_m', 1e308), ('loa_m', 0.0),
                ('wind_kt', -50.0), ('hazard_dist_m', -1.0)]
        for key, value in bad:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                anchorage.calculate_anchorage(**{**self.ANCHORAGE, key: value})
        for key, value in [('depth_m', 'nan'), ('depth_m', '1e308'), ('depth_m', '-7'), ('wind_kt', '-50'), ('hazard_dist_m', 'nan')]:
            args = {**self.ANCHORAGE, key: value}
            self.assert_clean_cli_error('skills/anchorage-scope-swing/scripts/anchorage.py',
                                        *[f'--{k.replace("_", "-")}={v}' for k, v in args.items()])
        # unchanged: no hazard given, negative bow height / tide rise treated as zero
        res = anchorage.calculate_anchorage(7.0, -1.0, -1.0, 12.0, 0.0)
        self.assertEqual((res['vertical_drop_m'], res['hazard_clearance_m']), (7.0, None))

    def test_colregs_bearing(self) -> None:
        for value in (NAN, INF, -INF):
            with self.subTest(value=value), self.assertRaises(ValueError):
                colregs.evaluate_encounter('power', 'power', relative_bearing=value)
            self.assert_clean_cli_error('skills/colregs-verifier/scripts/colregs.py', f'--relative-bearing={value}')

    def test_cpa(self) -> None:
        for key in self.CPA:
            for value in (NAN, INF, -INF):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    cpa.compute_cpa_tcpa(**{**self.CPA, key: value})
        with self.assertRaises(ValueError):
            cpa.compute_cpa_tcpa(**{**self.CPA, 'tgt_sog_kt': 1e200})
        self.assert_clean_cli_error('skills/ais-cpa-tcpa/scripts/cpa.py',
                                    *[f'--{k.removesuffix("_kt").removesuffix("_deg").replace("_", "-")}={v}'
                                      for k, v in {**self.CPA, 'tgt_sog_kt': NAN}.items()])

    def test_horizon(self) -> None:
        for value in (NAN, INF, -INF, -1.0):
            for args in ((value, 1.0), (4.0, value)):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    horizon.compute_horizon(*args)
            self.assert_clean_cli_error('skills/radar-thermal-horizon/scripts/horizon.py', f'--sensor-height-m={value}', '--json')


class TestWeatherNoVerdict(unittest.TestCase):
    def assert_no_verdict(self, argv, payload=None, fetched=True) -> None:
        code, out, err, urls = run_weather(argv, forecast() if payload is None else payload)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(out, '')
        self.assertIn('error:', err)
        if not fetched:
            self.assertEqual(urls, [])

    def test_bad_position_or_window(self) -> None:
        for argv in (['--lat', '42.0'], ['--lon', '16.0'], ['--lat', 'nan', '--lon', 'nan'], ['--lat', 'inf', '--lon', '16'],
                     ['--lat', '435', '--lon', '16'], ['--lat', '43', '--lon', '181'], ['--place', 'vis', '--lat', '42'],
                     ['--place', 'vis', '--lat', '42', '--lon', '16'], ['--hours', '0'], ['--hours', '-5'], ['--hours', '121']):
            with self.subTest(argv=argv):
                self.assert_no_verdict(argv, fetched=False)

    def test_custom_position_is_the_one_forecast(self) -> None:
        code, out, err, urls = run_weather(['--lat', '42.0', '--lon', '17.5', '--json'], forecast())
        self.assertEqual(code, 0, err)
        self.assertEqual((json.loads(out)['lat'], json.loads(out)['lon']), (42.0, 17.5))
        self.assertTrue(all('latitude=42.0000&longitude=17.5000' in u for u in urls))

    def test_missing_or_broken_forecast(self) -> None:
        payloads = {'empty': {'hourly': {}}, 'no hourly': {'error': True}, 'not json': b'<html>', 'list': [],
                    'short': forecast(23), 'hourly list': {'hourly': [1]},
                    'no time': {'hourly': {k: v for k, v in forecast()['hourly'].items() if k != 'time'}},
                    'stale': forecast(time=hour_stamps(datetime(2000, 1, 1), 123))}
        for key in forecast()['hourly']:
            payloads[f'{key} empty'] = forecast(**{key: []})
            payloads[f'{key} all null'] = forecast(**{key: [None] * 123})
            payloads[f'{key} one gap'] = forecast(**{key: [1.0] * 5 + [None] + [1.0] * 117})
            for bad in (NAN, INF, 'x'):
                payloads[f'{key} {bad}'] = forecast(**{key: [bad] * 123})
        for key in forecast()['hourly']:
            if key != 'time':  # JSON true is not 1 kt, and a huge integer is not a traceback
                payloads[f'{key} boolean'] = forecast(**{key: [True] * 123})
                payloads[f'{key} huge integer'] = forecast(**{key: [10 ** 400] * 123})
        # A repeated hour is ambiguous: a later calm value must not replace a gale.
        twice = {k: v + [v[1]] for k, v in forecast()['hourly'].items()}
        twice['wind_gusts_10m'][1] = 60.0
        payloads['repeated hour'] = {'hourly': twice}
        for name, payload in payloads.items():
            with self.subTest(name):
                self.assert_no_verdict(['--place', 'split'], payload)

    def test_network_failure(self) -> None:
        with mock.patch.object(passage_brief.urllib.request, 'urlopen', side_effect=OSError('offline')), \
                mock.patch.object(sys, 'argv', ['passage_brief.py']), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as cm:
            passage_brief.main()
        self.assertEqual((cm.exception.code, out.getvalue()), (2, ''))
        self.assertIn('offline', err.getvalue())

    def test_truncated_or_garbled_response(self) -> None:
        errors = (http.client.IncompleteRead(b'{', 99), http.client.BadStatusLine('garbage'), http.client.LineTooLong('header line'))
        for error in errors:
            for stage in ('urlopen', 'read'):
                with self.subTest(error=type(error).__name__, stage=stage):
                    response = mock.MagicMock()
                    response.__enter__.return_value.read.side_effect = error
                    stub = {'side_effect': error} if stage == 'urlopen' else {'return_value': response}
                    with mock.patch.object(passage_brief.urllib.request, 'urlopen', **stub), \
                            mock.patch.object(sys, 'argv', ['passage_brief.py']), contextlib.redirect_stdout(io.StringIO()) as out, \
                            contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as cm:
                        passage_brief.main()
                    self.assertEqual((cm.exception.code, out.getvalue()), (2, ''))
                    self.assertIn('no verdict', err.getvalue())


class TestWeatherWindow(unittest.TestCase):
    """The verdict covers the hours from now, however late in the day the brief is run."""

    @staticmethod
    def open_meteo(api_now, gale_at=None):
        """A fetcher that lays out its series like Open-Meteo, calm except for a gale at one hour."""
        def fetch(url):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            hour = api_now.replace(minute=0, second=0, microsecond=0)
            if 'forecast_hours' in q:
                first = hour - timedelta(hours=int(q.get('past_hours', 0)))
                n = int(q.get('past_hours', 0)) + int(q['forecast_hours'])
            else:  # forecast_days counts whole days from 00:00 UTC
                first, n = hour.replace(hour=0), 24 * int(q['forecast_days'])
            hourly = forecast(n)['hourly']
            hourly['time'] = hour_stamps(first, n)
            if gale_at is not None and gale_at.strftime('%Y-%m-%dT%H:%M') in hourly['time']:
                i = hourly['time'].index(gale_at.strftime('%Y-%m-%dT%H:%M'))
                hourly['wind_gusts_10m'][i], hourly['wave_height'][i] = 55.0, 3.5
            return {'hourly': hourly}
        return fetch

    def brief(self, now, hours, gale_at=None, api_now=None):
        return passage_brief.fetch_brief('x', 43.5, 16.4, hours, fetcher=self.open_meteo(api_now or now, gale_at), now=now)

    def test_gale_after_midnight(self) -> None:
        now = datetime(2026, 12, 22, 22, 0, tzinfo=timezone.utc)
        res = self.brief(now, 24, gale_at=now + timedelta(hours=3))
        self.assertEqual((res['verdict'], res['max_gust_kt'], res['max_wave_m']), ('NO-GO', 55.0, 3.5))

    def test_window_is_exactly_the_hours_ahead(self) -> None:
        # Every window length, at the start, middle and end of early and late hours.
        for hours in range(1, 121):
            for hh, mm in ((0, 0), (14, 22), (23, 59)):
                now = datetime(2026, 12, 31, hh, mm, tzinfo=timezone.utc)
                first = now.replace(minute=0)
                last = first + timedelta(hours=hours + (mm > 0))
                for offset, verdict in ((-1, 'GO'), (0, 'NO-GO'), (None, 'NO-GO'), (1, 'GO')):
                    gale = last if offset is None else (first if offset <= 0 else last) + timedelta(hours=offset)
                    with self.subTest(hours=hours, now=now, gale=gale):
                        self.assertEqual(self.brief(now, hours, gale)['verdict'], verdict)

    def test_hour_rolls_over_during_the_request(self) -> None:
        now = datetime(2026, 12, 22, 14, 59, 59, tzinfo=timezone.utc)
        for hours in (1, 24, 120):
            for api_now in (now + timedelta(seconds=2), now - timedelta(minutes=59)):
                with self.subTest(hours=hours, api_now=api_now):
                    self.assertEqual(self.brief(now, hours, api_now=api_now)['verdict'], 'GO')

    def test_computer_clock_error(self) -> None:
        # Two hours off either way gives no verdict; less than that can shift the window, as SPEC.md states.
        now = datetime(2026, 12, 22, 14, 22, tzinfo=timezone.utc)
        for hours in (1, 24, 120):
            for error in (-2, 2):
                with self.subTest(hours=hours, error=error), self.assertRaises(ValueError):
                    self.brief(now + timedelta(hours=error), hours, api_now=now)
            with self.subTest(hours=hours, error=-1):
                slow = self.brief(now - timedelta(hours=1), hours, gale_at=now.replace(minute=0) - timedelta(hours=1), api_now=now)
                self.assertEqual(slow['verdict'], 'NO-GO')

    def test_series_that_misses_the_window_gives_no_verdict(self) -> None:
        now = datetime(2026, 12, 22, 14, 22, tzinfo=timezone.utc)
        for drift in (-3, 3, -48, 48):
            with self.subTest(drift=drift), self.assertRaises(ValueError):
                self.brief(now, 24, api_now=now + timedelta(hours=drift))


class TestCpaRanges(unittest.TestCase):
    CPA = TestInvalidInputRejected.CPA

    def test_out_of_range_rejected(self) -> None:
        for who in ('own', 'tgt'):
            for key, value in [('lat', 91.0), ('lat', -90.5), ('lat', 435.33), ('lon', 181.0), ('lon', -180.5),
                               ('sog_kt', 102.3), ('sog_kt', -1.0), ('cog_deg', 360.0), ('cog_deg', -1.0)]:
                with self.subTest(who=who, key=key, value=value), self.assertRaises(ValueError):
                    cpa.compute_cpa_tcpa(**{**self.CPA, f'{who}_{key}': value})

    def test_parallel_course_classified_by_distance(self) -> None:
        # Same course and speed: range never changes, TCPA is 0, so CPA alone decides.
        for offset_nm, risk in [(0.044, 'CRITICAL'), (0.4, 'WARNING'), (0.8, 'MONITOR'), (1.5, 'CLEAR')]:
            for cog in (0.0, 90.0, 217.0):
                with self.subTest(offset_nm=offset_nm, cog=cog):
                    res = cpa.compute_cpa_tcpa(43.5, 16.4, 8, cog, 43.5 + offset_nm / 60, 16.4, 8, cog)
                    self.assertEqual((res['risk'], res['tcpa_min'], res['closing']), (risk, 0.0, False))

    def test_abeam_at_cpa_now(self) -> None:
        # Same course, different speed, exactly abeam: TCPA 0 despite floating-point noise in either direction.
        for cog, dlat, dlon in [(0.0, 0.0, 0.001), (90.0, 0.001, 0.0), (90.0, -0.001, 0.0), (180.0, 0.0, 0.001), (270.0, 0.001, 0.0)]:
            for tgt_sog in (6.0, 10.0):
                with self.subTest(cog=cog, dlat=dlat, tgt_sog=tgt_sog):
                    res = cpa.compute_cpa_tcpa(43.5, 16.4, 8, cog, 43.5 + dlat, 16.4 + dlon, tgt_sog, cog)
                    self.assertEqual((res['risk'], res['tcpa_min']), ('CRITICAL', 0.0))

    def test_antimeridian(self) -> None:
        for own_lon, tgt_lon in [(179.999, -179.999), (-179.999, 179.999)]:
            res = cpa.compute_cpa_tcpa(0.0, own_lon, 0, 0, 0.0, tgt_lon, 0, 0)
            self.assertEqual((res['range_nm'], res['risk']), (0.12, 'CRITICAL'))

    def test_cli_labels_parallel_target_steady(self) -> None:
        r = run_script(['skills/ais-cpa-tcpa/scripts/cpa.py', '--own-lat', '43.5', '--own-lon', '16.4', '--own-sog', '8',
                        '--own-cog', '0', '--tgt-lat', '43.5', '--tgt-lon', '16.401', '--tgt-sog', '8', '--tgt-cog', '0'])
        self.assertIn('CRITICAL (steady)', r.stdout)


class TestNmeaInvalid(unittest.TestCase):
    SCRIPT = 'skills/nmea-signalk-debug/scripts/nmea_debug.py'

    @staticmethod
    def sentence(body: str) -> str:
        return f'${body}*{nmea_debug.nmea_checksum(body)}'

    def test_malformed_rejected(self) -> None:
        rmc = 'GPRMC,123519,A,4330.486,N,01626.412,E,7.4,142.0,171226,003.1,E'
        bodies = ['', 'GPHDT', 'GPHDT,27x,T', 'GPHDT,nan,T', 'GPHDT,inf,T', 'GPHDT,361,T', 'GPDBT,1,f,-2,M',
                  'IIMWV,400,R,10,N,A', 'IIMWV,40,X,10,N,A', 'IIMWV,40,R,-1,N,A', 'IIMWV,40,R,10,Z,A', 'GPRMC,123519,A',
                  rmc.replace('4330.486', 'x.5'), rmc.replace('4330.486', '4375.000'), rmc.replace('4330.486', '9130.000'),
                  rmc.replace(',N,', ',Q,'), rmc.replace('01626.412', '18100.000'), rmc.replace(',7.4,', ',-7.4,'),
                  'GPTXT,é', 'GPGGA,1', 'GPGGA,123519,4330.486,N,01626.412,E,1,08,0.9,2.4,M,43.9,M,']
        for s in ['GPHDT,274.07,T*03', *map(self.sentence, bodies)]:
            with self.subTest(s), self.assertRaises(ValueError):
                nmea_debug.parse_nmea0183(s)

    def test_cli_clean_errors(self) -> None:
        for argv in (['--nmea', 'GPHDT,274.07,T*03'], ['--nmea', '$GPHDT,27x,T*00'], ['--nmea', '$GPHDT,nan,T*00'],
                     ['--nmea', ''], ['--pgn', '1'], ['--pgn', '130306', '--nmea', '$GPHDT,1,T*00']):
            with self.subTest(argv=argv):
                r = run_script([self.SCRIPT, *argv])
                self.assertEqual((r.returncode, r.stdout), (2, ''), r.stderr)
                self.assertNotIn('Traceback', r.stderr)

    def test_valid_sentences_still_decode(self) -> None:
        for body in ('GPHDT,274.07,T', 'GPHDT,,T', 'IIMWV,40,T,10,M,V', 'GPRMC,123519,V,,,,,,,171226,,', 'SDDBT,,f,,M,,F',
                     'PUBX,00,1', 'GPGGA,123519,4330.486,N,01626.412,E,1,08,0.9,2.4,M,43.9,M,,'):
            with self.subTest(body):
                self.assertTrue(nmea_debug.parse_nmea0183(self.sentence(body))['checksum_valid'])


class TestNmeaGga(unittest.TestCase):
    SCRIPT = 'skills/nmea-signalk-debug/scripts/nmea_debug.py'
    FIX = 'GPGGA,123519,4330.486,N,01626.412,E,1,08,0.9,2.4,M,43.9,M,,'.split(',')
    PATHS = {'lat': 'navigation.position', 'fix_quality': 'navigation.gnss.methodQuality',
             'satellites': 'navigation.gnss.satellites', 'hdop': 'navigation.gnss.horizontalDilution',
             'altitude_m': 'navigation.gnss.antennaAltitude', 'geoid_separation_m': 'navigation.gnss.geoidalSeparation',
             'dgps_age_s': 'navigation.gnss.differentialAge',
             'dgps_station_id': 'navigation.gnss.differentialReference'}

    @classmethod
    def body(cls, **fields: str) -> str:
        names = ('address', 'time', 'lat', 'ns', 'lon', 'ew', 'quality', 'sats', 'hdop', 'alt', 'alt_unit',
                 'geoid', 'geoid_unit', 'age', 'station')
        parts = list(cls.FIX)
        for name, value in fields.items():
            parts[names.index(name)] = value
        return ','.join(parts)

    @classmethod
    def decode(cls, **fields: str) -> dict:
        return nmea_debug.parse_nmea0183(TestNmeaInvalid.sentence(cls.body(**fields)))['decoded']

    def test_fix_decodes(self) -> None:
        res = nmea_debug.parse_nmea0183('$GPGGA,123519,4330.486,N,01626.412,E,1,08,0.9,2.4,M,43.9,M,,*4C')
        self.assertTrue(res['checksum_valid'])
        want = {'utc_time': '123519', 'fix_quality': 1, 'fix_quality_text': 'GNSS Fix', 'valid': True,
                'lat': 43.5081, 'lon': 16.4402, 'satellites': 8, 'hdop': 0.9, 'altitude_m': 2.4,
                'geoid_separation_m': 43.9, 'dgps_age_s': None, 'dgps_station_id': None}
        decoded = res['decoded']
        self.assertEqual({k: decoded.get(k) for k in want}, want)
        self.assertEqual(decoded['signalk'], [self.PATHS[k] for k in (
            'lat', 'fix_quality', 'satellites', 'hdop', 'altitude_m', 'geoid_separation_m')])
        self.assertEqual(self.decode(address='GNGGA'), decoded)

    def test_no_fix_sentence(self) -> None:
        decoded = nmea_debug.parse_nmea0183('$GPGGA,123519,,,,,0,00,99.9,,M,,M,,*7C')['decoded']
        self.assertEqual((decoded['lat'], decoded['lon'], decoded['valid'], decoded['satellites']), (None, None, False, 0))
        self.assertNotIn('navigation.position', decoded['signalk'])

    def test_cold_start_without_time_is_null(self) -> None:
        res = nmea_debug.parse_nmea0183('$GPGGA,,,,,,0,00,99.99,,,,,,*48')
        self.assertTrue(res['checksum_valid'])
        self.assertIsNone(res['decoded']['utc_time'])

    def test_every_empty_field_is_null(self) -> None:
        """Each field emptied in turn, and all at once: the decoded key is null, never ''."""
        keys = {'time': 'utc_time', 'lat': 'lat', 'lon': 'lon', 'quality': 'fix_quality', 'sats': 'satellites',
                'hdop': 'hdop', 'alt': 'altitude_m', 'geoid': 'geoid_separation_m', 'age': 'dgps_age_s',
                'station': 'dgps_station_id'}
        for name, key in keys.items():
            with self.subTest(name):
                self.assertIsNone(self.decode(**{name: ''})[key])
        empty = self.decode(**{name: '' for name in (*keys, 'ns', 'ew', 'alt_unit', 'geoid_unit')})
        self.assertEqual(empty, {**dict.fromkeys(keys.values()), 'fix_quality_text': None, 'valid': False,
                                 'signalk': []})

    def test_hemispheres_negative_heights_and_dgps(self) -> None:
        d = self.decode(ns='S', ew='W', quality='2', alt='-3.5', geoid='-30.2', age='4.5', station='1023', sats='17')
        self.assertEqual((d['lat'], d['lon'], d['altitude_m'], d['geoid_separation_m']), (-43.5081, -16.4402, -3.5, -30.2))
        self.assertEqual((d['dgps_age_s'], d['dgps_station_id'], d['satellites']), (4.5, 1023, 17))
        self.assertEqual(d['signalk'], list(self.PATHS.values()))

    def test_position_only_with_a_fix(self) -> None:
        """Every quality value against latitude and longitude present or missing."""
        qualities = ('', *'0123456789')
        for quality, has_lat, has_lon in itertools.product(qualities, (True, False), (True, False)):
            with self.subTest(quality=quality, has_lat=has_lat, has_lon=has_lon):
                fields = {'quality': quality, 'age': '3', 'station': '7'}
                if not has_lat:
                    fields.update(lat='', ns='')
                if not has_lon:
                    fields.update(lon='', ew='')
                if quality == '9':
                    with self.assertRaises(ValueError):
                        self.decode(**fields)
                    continue
                d = self.decode(**fields)
                fix = quality not in ('', '0')
                position = fix and has_lat and has_lon
                self.assertEqual((d['lat'], d['lon']), (43.5081, 16.4402) if position else (None, None))
                self.assertEqual(d['valid'], position and quality in '12345')
                self.assertEqual((d['altitude_m'], d['geoid_separation_m']), (2.4, 43.9) if fix else (None, None))
                self.assertEqual(d['signalk'], [path for key, path in self.PATHS.items()
                                                if (position if key == 'lat' else d[key] is not None)])

    def test_malformed_rejected(self) -> None:
        cases = [{'quality': q} for q in ('9', 'abc', '01', '-1', ' 1')]
        cases += [{'ns': ''}, {'ns': 'E'}, {'ew': ''}, {'ew': 'N'}, {'lat': '4375.000'}, {'lon': 'x'},
                  {'alt_unit': 'F'}, {'geoid_unit': 'F'}, {'alt': 'x'}, {'alt': 'inf'}, {'geoid': 'nan'},
                  {'hdop': '-1'}, {'age': '-1'}, {'sats': '8.5'}, {'sats': '-1'}, {'sats': '1_0'}, {'sats': '+8'},
                  {'station': '1024'}, {'station': '1.5'}]
        # A lost fix does not excuse a malformed field.
        cases += [{**case, 'quality': '0'} for case in
                  ({'lat': '4375.000'}, {'ew': ''}, {'alt': 'x'}, {'alt_unit': 'F'}, {'geoid': 'x'})]
        for case in cases:
            with self.subTest(case), self.assertRaises(ValueError):
                self.decode(**case)

    def test_cli_truncated_gives_no_result(self) -> None:
        for body in ('GPGGA,1', 'GPGGA,123519,4330.486,N,01626.412,E,1'):
            r = run_script([self.SCRIPT, '--nmea', TestNmeaInvalid.sentence(body)])
            self.assertEqual((r.returncode, r.stdout), (2, ''), r.stderr)

    def test_every_one_or_two_field_mutation_is_safe(self) -> None:
        values = ('', 'A', 'M', 'N', 'S', 'E', 'W', '0', '1', '6', '9', '-1', 'nan', 'inf', '1e999', '4330.5', '999999')
        decoded = 0
        for i, j in itertools.combinations_with_replacement(range(1, len(self.FIX)), 2):
            for a, b in itertools.product(values, repeat=2):
                parts = list(self.FIX)
                parts[i], parts[j] = a, b
                try:
                    res = nmea_debug.parse_nmea0183('$' + ','.join(parts))
                except ValueError:
                    continue
                json.dumps(res, allow_nan=False)
                d = res['decoded']
                self.assertNotIn('', d.values(), parts)
                has_position = d['lat'] is not None
                self.assertEqual(has_position, d['lon'] is not None, parts)
                self.assertEqual(has_position, 'navigation.position' in d['signalk'], parts)
                if d['valid']:
                    self.assertTrue(has_position, parts)
                if not d['fix_quality']:
                    self.assertEqual((d['lat'], d['altitude_m'], d['geoid_separation_m']), (None, None, None), parts)
                decoded += 1
        self.assertGreater(decoded, 1000)


class TestNmeaRmc(unittest.TestCase):
    FIX = 'GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W'.split(',')
    NAMES = ('address', 'time', 'status', 'lat', 'ns', 'lon', 'ew', 'sog', 'cog', 'date')
    PATHS = {'lat': 'navigation.position', 'sog_kt': 'navigation.speedOverGround',
             'cog_deg': 'navigation.courseOverGroundTrue'}

    @classmethod
    def decode(cls, **fields: str) -> dict:
        parts = list(cls.FIX)
        for name, value in fields.items():
            parts[cls.NAMES.index(name)] = value
        return nmea_debug.parse_nmea0183(TestNmeaInvalid.sentence(','.join(parts)))['decoded']

    def test_void_rmc_reports_no_fix(self) -> None:
        res = nmea_debug.parse_nmea0183(
            '$GPRMC,123519,V,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*7D')
        self.assertTrue(res['checksum_valid'])
        d = res['decoded']
        self.assertEqual((d['valid'], d['lat'], d['lon'], d['sog_kt'], d['cog_deg'], d['signalk']),
                         (False, None, None, None, None, []))
        self.assertEqual(res['fields'][2:8], ['4807.038', 'N', '01131.000', 'E', '022.4', '084.4'])

    def test_values_only_from_an_active_sentence(self) -> None:
        """Every status against latitude, longitude, speed and course each present or missing."""
        for status, *has in itertools.product(('A', 'V', ''), *[(True, False)] * 4):
            has_lat, has_lon, has_sog, has_cog = has
            with self.subTest(status=status, has=has):
                fields = {'status': status}
                if not has_lat:
                    fields.update(lat='', ns='')
                if not has_lon:
                    fields.update(lon='', ew='')
                if not has_sog:
                    fields.update(sog='')
                if not has_cog:
                    fields.update(cog='')
                d = self.decode(**fields)
                active = status == 'A'
                position = active and has_lat and has_lon
                want = {'lat': 48.1173 if position else None, 'lon': 11.516667 if position else None,
                        'sog_kt': 22.4 if active and has_sog else None,
                        'cog_deg': 84.4 if active and has_cog else None}
                self.assertEqual({k: d[k] for k in want}, want)
                self.assertIs(d['valid'], position)
                self.assertEqual(d['signalk'], [path for key, path in self.PATHS.items() if want[key] is not None])

    def test_zero_values_are_kept(self) -> None:
        d = self.decode(lat='0000.000', lon='00000.000', sog='0', cog='0')
        self.assertEqual((d['valid'], d['lat'], d['lon'], d['sog_kt'], d['cog_deg']), (True, 0, 0, 0, 0))
        self.assertEqual(d['signalk'], list(self.PATHS.values()))

    def test_void_still_rejects_malformed_fields(self) -> None:
        for case in ({'lat': '4375.000'}, {'lat': 'x'}, {'ns': ''}, {'lon': '18100.000'}, {'ew': 'N'},
                     {'sog': '-1'}, {'sog': 'nan'}, {'cog': '361'}):
            for status in ('V', ''):
                with self.subTest(case=case, status=status), self.assertRaises(ValueError):
                    self.decode(status=status, **case)

    def test_any_talker_and_checksum_leave_decoding_alone(self) -> None:
        for status in ('A', 'V'):
            decoded = self.decode(status=status)
            self.assertEqual(self.decode(address='GNRMC', status=status), decoded)
            body = ','.join([*self.FIX[:2], status, *self.FIX[3:]])
            bad = nmea_debug.parse_nmea0183(f'${body}*ZZ')
            self.assertFalse(bad['checksum_valid'])
            self.assertEqual(bad['decoded'], decoded)


class TestColregsSignalInput(unittest.TestCase):
    def test_signal_lookup_still_validates_bearing(self) -> None:
        r = run_script(['skills/colregs-verifier/scripts/colregs.py', '--signal', '1-short', '--relative-bearing', 'nan'])
        self.assertEqual((r.returncode, r.stdout), (2, ''), r.stderr)


class TestExhaustive(unittest.TestCase):
    """Bounded machine checks of the SPEC invariants over every combination of a fixed grid."""

    def test_cpa_risk_matches_documented_thresholds(self) -> None:
        offsets = (-0.02, -0.007, -0.001, 0.0, 0.001, 0.007, 0.02)
        courses = (0, 45, 90, 180, 270, 315)
        checked = 0
        for dlat, dlon, s1, c1, s2, c2 in itertools.product(offsets, offsets, (0, 8), courses, (0, 8, 14), courses):
            r = cpa.compute_cpa_tcpa(43.5, 16.4, s1, c1, 43.5 + dlat, 16.4 + dlon, s2, c2)
            d, t = r['cpa_nm'], r['tcpa_min']
            # reported values are rounded: skip the few cases sitting on a threshold
            if any(abs(d - x) <= 0.001 for x in (0.25, 0.5, 1.0)) or any(abs(t - x) <= 0.01 for x in (15.0, 30.0)):
                continue
            if t < 0 or d > 1.0:
                want = 'CLEAR'
            elif d <= 0.25 and t <= 15:
                want = 'CRITICAL'
            elif d <= 0.5 and t <= 30:
                want = 'WARNING'
            else:
                want = 'MONITOR'
            self.assertEqual(r['risk'], want, (dlat, dlon, s1, c1, s2, c2, r))
            checked += 1
        self.assertGreater(checked, 10000)

    def test_colregs_astern_sector_is_stand_on_for_every_pair(self) -> None:
        checked = 0
        for own, target in itertools.product(colregs.HIERARCHY, repeat=2):
            for tenths in range(3600):
                res = colregs.evaluate_encounter(own, target, relative_bearing=tenths / 10)
                self.assertEqual(res['rule'] == 'COLREGs Rule 13 (Being Overtaken)',
                                 1125 < tenths < 2475, (own, target, tenths / 10))
                if 1125 < tenths < 2475:
                    self.assertEqual(res['own_role'], 'stand-on')
                checked += 1
        self.assertEqual(checked, len(colregs.HIERARCHY) ** 2 * 3600)

    def test_colregs_draught_constrained_sides_agree_at_every_tenth_of_a_degree(self) -> None:
        for tenths in range(3600):
            rb = tenths / 10
            astern = 1125 < tenths < 2475
            want = colregs.evaluate_encounter('power', 'power', relative_bearing=rb)['own_role']
            for target in ('power', 'cbd'):
                self.assertEqual(colregs.evaluate_encounter('cbd', target, relative_bearing=rb)['own_role'], want, rb)
            for other in ('power', 'sailing', 'fishing'):
                self.assertEqual(colregs.evaluate_encounter(other, 'cbd', relative_bearing=rb)['own_role'],
                                 'stand-on' if astern else 'not-impede', (other, rb))
            for other in ('sailing', 'fishing'):
                self.assertEqual(colregs.evaluate_encounter('cbd', other, relative_bearing=rb)['own_role'],
                                 'stand-on' if astern else 'give-way', (other, rb))

    def test_nmea_parser_rejects_cleanly_or_emits_strict_json(self) -> None:
        values = ('', 'A', 'N', 'E', '1', '-1', 'nan', 'inf', '1e999', '4330.5', '.', '999999')
        for kind, n in (('HDT', 1), ('DBT', 3), ('MWV', 5), ('RMC', 9), ('GGA', 14)):
            for i, j in itertools.product(range(n), repeat=2):
                for a, b in itertools.product(values, repeat=2):
                    fields = [''] * n
                    fields[i], fields[j] = a, b
                    try:
                        res = nmea_debug.parse_nmea0183(f'$GP{kind},' + ','.join(fields))
                    except ValueError:
                        continue
                    json.dumps(res, allow_nan=False)


class TestGrowthScoring(unittest.TestCase):
    def test_score_requires_real_github_and_ecosystem_traction(self) -> None:
        tools_dir = str(SKILLS_DIR.parent / 'tools')
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import jinni_growth

        links = {'https://korsar.ai': (True, 200), 'https://map.korsar.ai': (True, 200)}
        zero_gh = {'stars': 0, 'forks': 0, 'watchers': 0, 'views_14d': 0, 'clones_14d': 0}
        zero_eco = {'korsar_pv_7d': 0, 'korsar_uv_7d': 0, 'hf_downloads': 0, 'hf_likes': 0}
        s0, _, gaps0 = jinni_growth.compute_growth_score(True, 20, 10, links, True, zero_gh, zero_eco)
        self.assertLessEqual(s0, 35.0)
        self.assertTrue(any('github stars gap' in g for g in gaps0))

        grow_gh = {'stars': 40, 'forks': 8, 'watchers': 5, 'views_14d': 180, 'clones_14d': 30}
        grow_eco = {'korsar_pv_7d': 120, 'korsar_uv_7d': 60, 'hf_downloads': 1500, 'hf_likes': 10}
        s1, _, _ = jinni_growth.compute_growth_score(True, 20, 10, links, True, grow_gh, grow_eco)
        self.assertGreater(s1, s0 + 35.0)


if __name__ == '__main__':
    unittest.main()
