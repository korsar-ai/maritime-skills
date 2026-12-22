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

## Safety rules

Invalid input gets no verdict: the CLI exits 2 with a message and prints no result. What counts as invalid:

- `adriatic-weather-passage`: only one of `--lat`/`--lon`; `--place` together with coordinates; a position outside [-90, 90] × [-180, 180] or non-finite; `--hours` outside 1..120; a network failure; or a forecast that lacks any hour of the window for wind speed, gusts, direction, wave height or period (empty, null, short, negative or non-finite). Missing data is never read as calm.
- `anchorage-scope-swing`: non-finite input or results, zero or negative depth and LOA, negative wind or hazard distance. A missing hazard distance is allowed; negative bow height and tide rise count as zero.
- `colregs-verifier`: a non-finite relative bearing, also with `--signal`.
- `ais-cpa-tcpa`: latitude outside [-90, 90], longitude outside [-180, 180], SOG outside [0, 102.3), COG outside [0, 360), or any non-finite value. This excludes the AIS "not available" values.
- `nmea-signalk-debug`: no `$`/`!` or address field, non-ASCII text, a truncated RMC, MWV, HDT or DBT sentence, a malformed, non-finite or out-of-range decoded field, an unknown PGN, or both `--nmea` and `--pgn`. A wrong checksum is not an error: it is the result (`checksum_valid: false`).
- `radar-thermal-horizon`: non-finite or negative heights.
- `dead-reckoning-fix`: as described under the skills catalog, plus a DR latitude that rounds to ±90 at 5 decimals (within about 0.6 m of a pole), so every reported `dr_lat` is inside (-90, 90).

## CPA classification

`CRITICAL`: CPA ≤ 0.25 NM and 0 ≤ TCPA ≤ 15 min. `WARNING`: CPA ≤ 0.50 NM and 0 ≤ TCPA ≤ 30 min. `MONITOR`: CPA ≤ 1.00 NM and TCPA ≥ 0. Otherwise `CLEAR`. TCPA within 1e-6 h of zero counts as zero, so parallel-course and abeam-at-CPA targets are classified by current range. Longitude differences take the shorter way round the antimeridian.

## Documented examples

Every `python3 skills/...` command in a `bash` block of `README.md` or a `SKILL.md` runs successfully. A `text` block directly after a command is its exact output, except for the live weather brief. NMEA example sentences carry valid checksums. `tests/` enforces this; weather commands run there with the network stubbed. It also checks the CPA thresholds and the NMEA parser over every combination of a fixed input grid.

## Development environment

`flake.nix` (pinned by `flake.lock`) provides Python 3, GNU Make and CA certificates. `make prove` runs the unit tests and CLI smoke checks.

## Quality & Growth Metric (`maritime_skills_score`)

`tools/jinni_growth.py` outputs a single finite float on the final line of stdout:

- `40` pts: full deterministic unit test suite passes
- up to `30` pts: `3` pts per valid, tested skill (capped at 10 skills)
- `15` pts: live HTTP health of ecosystem links (`https://map.korsar.ai`, `https://korsar.ai/sentinel`)
- `15` pts: complete documentation (`README.md`, `SPEC.md`, `LICENSE`)
- `+ 5 * stars + 10 * forks`: live GitHub adoption multiplier

Daily iterations improve the score by adding verified maritime skills with tests, sharpening documentation/examples, fixing edge-case bugs, and validating ecosystem links.
