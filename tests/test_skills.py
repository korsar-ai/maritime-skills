#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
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


class TestSkillMetadata(unittest.TestCase):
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


if __name__ == '__main__':
    unittest.main()
