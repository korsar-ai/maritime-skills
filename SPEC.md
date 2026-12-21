# SPEC — `korsar-ai/maritime-skills`

## Purpose

Provide an open-source, zero-dependency catalog of Agent Skills (`SKILL.md` + Python 3 stdlib CLI tools) for maritime navigation, safety verification, weather passage briefs, and marine bus debugging.

## Structure

- `skills/<skill-name>/SKILL.md` — YAML frontmatter (`name`, `description`) and concise agent instructions invoking the bundled CLI.
- `skills/<skill-name>/scripts/*.py` — Pure Python 3 stdlib CLI tools supporting `--help` and `--json` output.
- `tests/test_skills.py` — Deterministic unit, geometry, checksum, and metadata validation tests (`make test`, `make e2e`, `make prove`).
- `tools/jinni_growth.py` — Daily verification and adoption telemetry loop (`make iteration`).

## Skills catalog

10 skills (the scoring cap): adriatic-weather-passage, colregs-verifier, anchorage-scope-swing, ais-cpa-tcpa, nmea-signalk-debug, radar-thermal-horizon, tide-rule-of-twelfths (rule of twelfths, interpolated), dead-reckoning-fix (rhumb-line DR, set and drift), fuel-range-endurance (reserve fraction default 1/3), distance-off-dip (vertical angle, dip = 1.76·√h arcmin). New calculators reject negative, zero-where-meaningless and non-finite (NaN/inf) input with a non-zero exit; finite inputs whose result overflows to a non-finite value are rejected too (never `Infinity` in JSON); `dead-reckoning-fix` rejects set/drift when the DR track spans 180° of longitude or more (the inverse takes the shorter way round); `dead-reckoning-fix` reports set in [0, 360) (never 360.0); `distance-off-dip` rejects angles so small the tangent underflows to zero; and `tests/` enforces that every skill script runs `--help` successfully and that the parsed frontmatter `name:` equals its directory.

## Quality & Growth Metric (`maritime_skills_score`)

`tools/jinni_growth.py` outputs a single finite float on the final line of stdout:

- `40` pts: full deterministic unit test suite passes
- up to `30` pts: `3` pts per valid, tested skill (capped at 10 skills)
- `15` pts: live HTTP health of ecosystem links (`https://map.korsar.ai`, `https://korsar.ai/sentinel`)
- `15` pts: complete documentation (`README.md`, `SPEC.md`, `LICENSE`)
- `+ 5 * stars + 10 * forks`: live GitHub adoption multiplier

Daily iterations improve the score by adding verified maritime skills with tests, sharpening documentation/examples, fixing edge-case bugs, and validating ecosystem links.
