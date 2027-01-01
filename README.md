# maritime-skills

Deterministic, zero-dependency **Agent Skills** for maritime navigation, coastal passage planning, COLREGs verification, anchorage safety, AIS collision math, and NMEA 0183 / NMEA 2000 / SignalK diagnostics.

LLMs routinely hallucinate COLREGs priority overrides, miscompute CPA/TCPA vectors, invent NMEA XOR checksums, and guess anchor swing radii. Every skill in this repo pairs a standard `SKILL.md` with a verified, pure-Python 3 stdlib CLI so coding and sailing agents compute exact answers instead of guessing.

Built by [Korsar](https://korsar.ai/sentinel) · Live Adriatic charts & telemetry at [map.korsar.ai](https://map.korsar.ai)

---

## Install (1 line)

In **Claude Code** (2.1.292 or later), install all the skills as one plugin:

```bash
claude plugin install maritime-skills --marketplace korsar-ai/maritime-skills
```

On an older Claude Code, use two commands:

```bash
claude plugin marketplace add korsar-ai/maritime-skills
claude plugin install maritime-skills@korsar-maritime
```

Plugin skills are named `maritime-skills:<skill>`. If you already copied them into `~/.claude/skills`, remove those copies, or each skill appears twice. To update later:

```bash
claude plugin marketplace update korsar-maritime
claude plugin update maritime-skills@korsar-maritime
```

For **Codex**, **Cursor**, **Antigravity**, and any other agent supporting the open `SKILL.md` format:

```bash
# Universal Agent Skills CLI (skills.sh)
npx skills add korsar-ai/maritime-skills
```

Or install directly into a local skills directory:

```bash
git clone https://github.com/korsar-ai/maritime-skills.git
mkdir -p ~/.claude/skills ~/.agents/skills
cp -R maritime-skills/skills/* ~/.claude/skills/       # Claude Code
cp -R maritime-skills/skills/* ~/.agents/skills/       # Codex / Antigravity / Cursor
```

No `pip install`, no API keys, no runtime dependencies beyond Python 3.10+.

---

## Included Skills

| Skill | What it computes | CLI |
| --- | --- | --- |
| [`adriatic-weather-passage`](skills/adriatic-weather-passage/SKILL.md) | Live Open-Meteo wind, gusts & swell for 12 Adriatic harbours/channels (or any lat/lon), Bora/Jugo/Maestral regime classification, GO/CAUTION/NO-GO verdict, deep link to `map.korsar.ai` | `passage_brief.py` |
| [`colregs-verifier`](skills/colregs-verifier/SKILL.md) | Deterministic IMO 1972 COLREGs: Rule 13 overtaking override, Rule 18 vessel hierarchy, Rule 12 sailing tacks, Rule 14/15 power crossing/head-on, Rule 18(d) draught-constrained vessels, Rule 19 restricted visibility, Rule 34/35 sound signals | `colregs.py` |
| [`anchorage-scope-swing`](skills/anchorage-scope-swing/SKILL.md) | Vertical drop (depth + bow roller + tide), chain vs. mixed scope by wind & seabed holding, horizontal swing radius + LOA, hazard clearance verdict | `anchorage.py` |
| [`ais-cpa-tcpa`](skills/ais-cpa-tcpa/SKILL.md) | Exact Closest Point of Approach (NM), Time to CPA (min), true/relative bearing, closing/opening state, CRITICAL/WARNING/MONITOR/CLEAR classification | `cpa.py` |
| [`nmea-signalk-debug`](skills/nmea-signalk-debug/SKILL.md) | NMEA 0183 XOR checksum validator + RMC/GGA/MWV/HDT/DBT decoder + NMEA 2000 PGN lookup with SignalK path mapping | `nmea_debug.py` |
| [`radar-thermal-horizon`](skills/radar-thermal-horizon/SKILL.md) | Geometric optical/thermal horizon and 4/3-Earth radar/VHF horizon in NM & km for mast-mounted sensors | `horizon.py` |
| [`tide-rule-of-twelfths`](skills/tide-rule-of-twelfths/SKILL.md) | Tide height at any time between low and high water by rule of twelfths (interpolated, any duration) | `tide.py` |
| [`dead-reckoning-fix`](skills/dead-reckoning-fix/SKILL.md) | Rhumb-line DR position from course/speed/time, set & drift from an observed fix | `dr.py` |
| [`fuel-range-endurance`](skills/fuel-range-endurance/SKILL.md) | Range and endurance with one-third (or custom) reserve; L / US gal / imp gal | `fuel.py` |
| [`distance-off-dip`](skills/distance-off-dip/SKILL.md) | Distance off by vertical sextant angle and dip of the horizon (1.76·√h′) | `dist_off.py` |

---

## Example Outputs

### 1. Live Adriatic Passage Brief
```bash
python3 skills/adriatic-weather-passage/scripts/passage_brief.py --place split --hours 24
```
```text
Split Channel (43.5081N, 16.4402E) — Next 24h
Verdict:     GO — Favorable coastal conditions; maintain normal watch and VHF monitoring.
Wind:        up to 11.4 kt, gusts 16.2 kt from 312°T
Regime:      Maestral (NW — thermal afternoon breeze)
Sea state:   max wave 0.55 m @ 4.1 s
Live chart:  https://map.korsar.ai/#10/43.5081/16.4402
```

### 2. COLREGs Overtaking & Crossing Verification
```bash
python3 skills/colregs-verifier/scripts/colregs.py --own sailing --target power --overtaking
```
```text
rule: COLREGs Rule 13 (Overtaking)
own_role: give-way
action: Keep well clear of the overtaken vessel on either side until finally past and clear. Rule 13 overrides Rule 18 and sailing rules.
note: Overtaking applies when approaching from more than 22.5° abaft the target vessel's beam. When in doubt, assume you are overtaking.
```

In fog, when you cannot see the other vessel, add `--not-in-sight`; neither vessel stands on (Rule 19):

```bash
python3 skills/colregs-verifier/scripts/colregs.py --own power --target power --relative-bearing 315 --not-in-sight
```
```text
rule: COLREGs Rule 19 (Restricted Visibility)
own_role: no-stand-on
action: Proceed at a safe speed; if power-driven, have engines ready to manoeuvre. If you detect her by radar alone, determine whether a close-quarters situation or risk of collision exists and, if so, act in ample time. Forward of the beam: so far as possible, do not alter course to port (except for a vessel you are overtaking). Unless you have determined there is no risk of collision: if you hear her fog signal apparently forward of your beam, or cannot avoid a close-quarters situation with her forward of your beam, reduce to the minimum speed at which you can keep your course, take all way off if necessary, and navigate with extreme caution until the danger of collision is over.
note: Applies only in or near restricted visibility while you cannot see her. Once she is in sight, omit --not-in-sight. The turn limits are Rule 19(d), written for radar-only detection; this tool applies them however she was detected.
```

### 3. AIS CPA / TCPA Collision Risk
```bash
python3 skills/ais-cpa-tcpa/scripts/cpa.py \
  --own-lat 43.500 --own-lon 16.400 --own-sog 8 --own-cog 0 \
  --tgt-lat 43.533 --tgt-lon 16.400 --tgt-sog 10 --tgt-cog 180
```
```text
Risk:             CRITICAL (closing)
Current range:    1.98 NM @ 0.0°T (rel 0.0°)
CPA / TCPA:       0.0 NM in 6.6 min (rel speed 18.0 kt)
```

### 4. Anchorage Scope & Swing Radius
```bash
python3 skills/anchorage-scope-swing/scripts/anchorage.py \
  --depth-m 7 --bow-height-m 1.3 --tide-rise-m 0.4 --loa-m 12.5 --wind-kt 22 --bottom sand --hazard-dist-m 70
```
```text
Status:          CAUTION
Vertical drop:   8.7 m
Scope ratio:     5.0:1 (chain, sand)
Rode to pay out: 43.5 m
Swing radius:    55.2 m (incl. 12.5 m LOA)
Hazard margin:   14.8 m
```

### 5. Does My GPS Have a Fix?
This GGA sentence has a valid checksum, but the receiver has no fix:

```bash
python3 skills/nmea-signalk-debug/scripts/nmea_debug.py --nmea '$GPGGA,123519,,,,,0,00,99.9,,M,,M,,*7C'
```
```text
{
  "talker": "GP",
  "type": "GGA",
  "checksum_valid": true,
  "checksum_given": "7C",
  "checksum_expected": "7C",
  "fields": [
    "123519",
    "",
    "",
    "",
    "",
    "0",
    "00",
    "99.9",
    "",
    "M",
    "",
    "M",
    "",
    ""
  ],
  "decoded": {
    "utc_time": "123519",
    "fix_quality": 0,
    "fix_quality_text": "no GPS",
    "valid": false,
    "lat": null,
    "lon": null,
    "satellites": 0,
    "hdop": 99.9,
    "altitude_m": null,
    "geoid_separation_m": null,
    "dgps_age_s": null,
    "dgps_station_id": null,
    "signalk": [
      "navigation.gnss.methodQuality",
      "navigation.gnss.satellites",
      "navigation.gnss.horizontalDilution"
    ]
  }
}
```

---

## Verification & Contributing

Run the deterministic unit suite and CLI smoke checks:

```bash
nix develop      # optional: pinned Python 3, make and CA certificates
make test        # unit tests, including every documented command and the manual install
make e2e         # CLI smoke run of the offline skills
make prove       # both
```

Run any skill from the repository root with `python3 skills/<skill>/scripts/<script>.py --help`. Invalid input or missing forecast data exits with status 2 and no verdict (see [SPEC.md](SPEC.md#safety-rules)).

Pull requests adding verified maritime skills (e.g. tidal stream harmonics, IALA Region A/B buoyage & light characteristics, VHF DSC channel/MMSI lookup, polar VMG routing, celestial sight reduction) are welcome — every skill must include a `SKILL.md`, a zero-dependency CLI script, and deterministic unit tests in `tests/`.

> **Safety notice:** These tools are decision-support aids for software agents, route research, and marine electronics debugging. They are not a certified ECDIS or substitute for official hydrographic charts, local notices to mariners, and seamanship under IMO COLREGs.

---

## License

MIT — see [LICENSE](LICENSE). Built by [Korsar](https://korsar.ai/sentinel) · Explore live charts at [map.korsar.ai](https://map.korsar.ai).
