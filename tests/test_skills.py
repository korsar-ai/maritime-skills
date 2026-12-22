#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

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
        res = passage_brief.summarize_forecast('Split Channel', 43.5081, 16.4402, weather, marine, hours=24)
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

    def test_rule14_and_15_power(self) -> None:
        self.assertEqual(colregs.evaluate_encounter('power', 'power', relative_bearing=2.0)['own_role'], 'both-give-way')
        self.assertEqual(colregs.evaluate_encounter('power', 'power', relative_bearing=45.0)['own_role'], 'give-way')
        self.assertEqual(colregs.evaluate_encounter('power', 'power', relative_bearing=315.0)['own_role'], 'stand-on')
        self.assertIn('Rule 13', colregs.evaluate_encounter('power', 'power', relative_bearing=180.0)['rule'])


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
