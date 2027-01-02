# SPEC — `korsar-ai/maritime-skills`

## Purpose & Product-First Principle

Provide an open-source, zero-dependency catalog of Agent Skills (`SKILL.md` + Python 3 stdlib CLI tools) for maritime navigation, safety verification, weather passage briefs, and marine bus debugging.

Growth is **product-first**: earn stars, forks, and usage by making every skill immediately useful, accurate, and effortless to run in one command — showcase ease of use and concrete real-world results rather than marketing fluff.

## Structure

- `skills/<skill-name>/SKILL.md` — YAML frontmatter (`name`, `description`) and concise agent instructions invoking the bundled CLI. Each skill folder is self-contained: its commands are written `python3 scripts/<script>.py`, relative to that folder, so they work wherever the folder is installed. `SKILL.md` says so.
- `skills/<skill-name>/scripts/*.py` — Pure Python 3 stdlib CLI tools supporting `--help` and `--json` output.
- `tests/test_skills.py` — Deterministic unit, geometry, checksum, metadata and plugin manifest validation tests (`make test`, `make e2e`, `make prove`).
- `tools/jinni_growth.py` — Daily verification and adoption telemetry loop (`make iteration`).

## Claude Code plugin

The repository root is a plugin marketplace, `korsar-maritime` (`.claude-plugin/marketplace.json`), with one plugin, `maritime-skills` (`.claude-plugin/plugin.json`, source `./`). Installing it loads every folder under `skills/` as `maritime-skills:<skill>`, with no agents, hooks, MCP or LSP servers. Neither manifest sets a `version`, so an install from git is versioned by commit and an update picks up new commits. `README.md` gives the one-command install, the two-command form for older Claude Code and the update commands. `tests/` checks the manifest fields and types and that the README commands name this repository, plugin and marketplace. It does not run `claude`, which the development shell does not provide: after changing a manifest, run `claude plugin validate .` and `claude plugin validate .claude-plugin/plugin.json`, then install from a git checkout.

## Skills catalog

10+ verified skills covering Adriatic weather passage briefs, COLREGs verification, anchorage scope & swing clearance, AIS CPA/TCPA, NMEA 2000/Signal K decoding, radar/thermal horizon, tide rule of twelfths, dead reckoning, fuel endurance, and vertical-angle distance off. All calculators reject invalid or non-finite inputs cleanly, emit finite JSON, and enforce frontmatter `name:` matching their directory.

## Safety rules

Invalid input gets no verdict: the CLI exits 2 with a message and prints no result. What counts as invalid:

- `adriatic-weather-passage`: only one of `--lat`/`--lon`; `--place` together with coordinates; a position outside [-90, 90] × [-180, 180] or non-finite; `--hours` outside 1..120; a network failure, including a truncated or malformed HTTP response; or a forecast that lacks any hour of the window (below) for wind speed, gusts, direction, wave height or period (empty, null, short, negative, non-finite, too large for a float or not a JSON number, such as `true`), or whose time stamps repeat or are not strings. Missing data is never read as calm.
- `anchorage-scope-swing`: non-finite input or results, zero or negative depth and LOA, negative wind or hazard distance. A missing hazard distance is allowed, but the status is then never `SAFE`: it is `CAUTION`, `hazard_clearance_m` is null and a `note` (also printed in text output) says swing clearance was not checked; negative bow height and tide rise count as zero. `--depth-m` is the lowest water depth during the stay and `--tide-rise-m` the rise above it: vertical drop, and so rode length, use high water (depth + bow height + tide rise), while horizontal reach and swing radius use low water (depth + bow height), where the same rode reaches furthest. The rode is taken as a straight line.
- `colregs-verifier`: a non-finite relative bearing, also with `--signal`.
- `ais-cpa-tcpa`: latitude outside [-90, 90], longitude outside [-180, 180], SOG outside [0, 102.3), COG outside [0, 360), or any non-finite value. This excludes the AIS "not available" values.
- `nmea-signalk-debug`: no `$`/`!` or address field, non-ASCII text, a truncated RMC, GGA, MWV, HDT or DBT sentence, a malformed, non-finite or out-of-range decoded field, an unknown PGN, or both `--nmea` and `--pgn`. A wrong checksum is not an error: it is the result (`checksum_valid: false`).
- `radar-thermal-horizon`: non-finite or negative heights.
- `dead-reckoning-fix`: non-finite input or results, latitude outside (-90, 90), longitude outside [-180, 180], negative speed or hours, only one observed coordinate, or a track that passes a pole. A DR latitude that rounds to ±90 at 5 decimals (within about 0.6 m of a pole) is rejected too, so every reported `dr_lat` is inside (-90, 90). Set and drift are rejected for zero hours, or when the DR track spans 180° of longitude or more (the inverse takes the shorter way round). `set_deg` is in [0, 360), never 360.0.
- `tide-rule-of-twelfths`: non-finite input or results, a duration of zero or less, high water below low water, or elapsed time outside 0..duration.
- `fuel-range-endurance`: non-finite input or results, negative fuel or speed, a burn rate of zero or less, or a reserve fraction outside [0, 1) (default 1/3).
- `distance-off-dip`: non-finite input or results, negative eye height, object height of zero or less, a vertical angle outside (0, 90), or an angle so small that the tangent underflows to zero.

## Weather window

A brief for `--hours N` run at time T (UTC) covers every hourly forecast value from the current hour (T rounded down) to the first full hour at or after T + N. Values are selected by their time stamps, so hours already passed (before the current hour) and hours beyond the window never affect the verdict, and a series that does not contain the whole window gives no verdict. Both Open-Meteo requests ask for `past_hours=1` and `forecast_hours=N+2`, which covers the window even if the hour rolls over during the request. The window is computed from the computer's clock: a clock wrong by two hours or more gives no verdict, while a smaller error can still give one, for a window shifted by that error. `tests/` checks the window edges for every N in 1..120.

## COLREGs classification

`colregs-verifier` applies the first that matches: `--not-in-sight` (below); `--overtaking` (give-way, Rule 13, whatever the bearing); a relative bearing, taken modulo 360, more than 112.5° and less than 247.5° (being overtaken: stand-on, Rule 13, for every pair of vessel types); the draught-constrained pairs (below); the Rule 18 ranking for other different types; Rule 12 tacks for two sailing vessels; Rule 14/15 by bearing for two power-driven vessels; otherwise a precaution. A bearing of exactly 112.5° or 247.5° is not in the astern sector. The being-overtaken verdict assumes the target is closing and says so: a bearing alone cannot show it, and a vessel that overtook the target and is not yet finally past and clear must pass `--overtaking` (Rule 13(d)). `tests/` checks the sector for every type pair at every 0.1°.

A vessel constrained by her draught (`cbd`) is power-driven (Rule 3(h)). As own vessel she is `give-way` to `sailing` and `fishing` (Rule 18(a)); against `power` or `cbd` she gets the Rule 14/15 role for the bearing, or `precaution` without one. `power`, `sailing` and `fishing` against `cbd` are `not-impede` (Rule 18(d)(i)) at any bearing outside the astern sector, or with none: act early, and the duty continues once there is risk of collision (Rule 8(f)). The action for `power` follows the bearing: head-on, alter to starboard; CBD to starboard, keep out of her way; CBD to port, she gives way but do not alter to port. `sailing` and `fishing` are told she keeps clear under Rule 18(a) and to regard her likely action. Encounters between `cbd` and `nuc`, `ram`, `seaplane` or `wig` follow the Rule 18 ranking. The notes say that Rules 9 and 10 (narrow channels, traffic lanes) are not modelled. `tests/` checks both sides of these pairs at every 0.1°.

`--not-in-sight` is for a vessel that cannot be seen in or near restricted visibility (Rule 19). Without it, every encounter verdict assumes the vessels are in sight of one another. With it, vessel types, tacks and `--overtaking` do not change the verdict: `own_role` is `no-stand-on`. The advice always gives safe speed (engines ready if power-driven), action in ample time on a radar-only detection, and, unless there is no risk of collision, minimum steerage speed or no way, with extreme caution, for a fog signal apparently forward of the beam or an unavoidable close-quarters situation forward of it. A bearing (modulo 360) under 90° or over 270° adds "do not alter course to port (except for a vessel you are overtaking)"; 90° to 270° inclusive adds "do not alter course towards her"; no bearing adds both. These turn limits are Rule 19(d), written for radar-only detection, and are applied however she was detected. `tests/` checks every type pair at every 0.1°.

## CPA classification

`CRITICAL`: CPA ≤ 0.25 NM and 0 ≤ TCPA ≤ 15 min. `WARNING`: CPA ≤ 0.50 NM and 0 ≤ TCPA ≤ 30 min. `MONITOR`: CPA ≤ 1.00 NM and TCPA ≥ 0. Otherwise `CLEAR`. TCPA within 1e-6 h of zero counts as zero, so parallel-course and abeam-at-CPA targets are classified by current range. Longitude differences take the shorter way round the antimeridian.

## GGA fix data

`nmea-signalk-debug` decodes GGA (any talker) to `utc_time`, `fix_quality`, `fix_quality_text`, `valid`, `lat`, `lon`, `satellites`, `hdop`, `altitude_m`, `geoid_separation_m`, `dgps_age_s` and `dgps_station_id`; an empty field, the time included, is null. A wrong or missing checksum does not change `valid`, which describes the fix only, so callers check `checksum_valid` too. Fix quality is empty or one digit 0–8 (9 is rejected). Satellites and station ID (0–1023) are digits only; HDOP and DGPS age are not negative; altitude and geoid separation may be negative, with unit `M` or empty. With quality 0 or empty, `lat`, `lon`, `altitude_m` and `geoid_separation_m` are null, though the sentence's values are still validated. `lat` and `lon` are both present or both null. `valid` is true only for quality 1–5 with a position; 6–8 keep the position with `valid: false`. `signalk` lists `navigation.position` and `navigation.gnss.{methodQuality, satellites, horizontalDilution, antennaAltitude, geoidalSeparation, differentialAge, differentialReference}`, each only when its value is present. Paths and quality wording follow `nmea0183-signalk`; blanking on an empty quality, and blanking geoid separation, are stricter than it. `tests/` checks every quality value with each coordinate present or missing, and every one- or two-field change to a complete sentence over a fixed grid, and that each empty field decodes to null.

## RMC fix data

`nmea-signalk-debug` decodes RMC (any talker) to `utc_time`, `valid`, `lat`, `lon`, `sog_kt`, `cog_deg` and `date_ddmmyy`. Status is `A`, `V` or empty. Unless it is `A`, `lat`, `lon`, `sog_kt` and `cog_deg` are null, though the sentence's values are still validated and stay in the raw `fields`. `lat` and `lon` are both present or both null. `valid` is true only for status `A` with a position; an empty speed or course is null and does not change it, and zero is a value. An empty time or date stays `""`. `signalk` lists `navigation.position`, `navigation.speedOverGround` and `navigation.courseOverGroundTrue`, each only when its value is present. A wrong or missing checksum does not change the decoding, so callers check `checksum_valid` too. Blanking on `V` follows `nmea0183-signalk`; blanking on an empty status is stricter than it. The mode indicator after the magnetic variation is not read, so status `A` with mode `N` (not valid) is still reported as a fix. `tests/` checks every status with latitude, longitude, speed and course each present or missing.

## Signal K wind paths

`nmea-signalk-debug` chooses wind paths under `environment.wind` by the wind's reference, never assuming apparent. MWV `R`: `angleApparent`, `speedApparent`. MWV `T`: `angleTrueWater`, `speedTrue`. An empty MWV reference: `reference` is `unknown` and `signalk` is `[]`. Status and checksum do not change the choice; any other reference is invalid input. The PGN 130306 lookup names the paths per Reference value: Apparent `speedApparent`/`angleApparent`; True (boat referenced) `speedTrue`/`angleTrueWater`; True (ground referenced to North) `speedOverGround`/`directionTrue`; Magnetic `directionMagnetic`; True (water referenced) has no mapping. `R`, `T` and the PGN table follow Signal K's `nmea0183-signalk` and `n2k-signalk`; reporting nothing for an empty reference is stricter than the former, which treats it as true. Decoded angles and speeds keep the sentence's units (0–360°, `units`), not Signal K's radians and m/s.

## Documented examples

Every `python3 skills/...` command in a `bash` block of `README.md` runs successfully from the repository root, and every `python3 scripts/...` command in a `bash` block of a `SKILL.md` runs successfully from a copy of that skill folder alone. A `text` block directly after a command is its exact output, except for the live weather brief. NMEA example sentences carry valid checksums. `tests/` enforces this, and that every skill script runs `--help` successfully; weather commands run there with the network stubbed. The README's manual install lines succeed on an empty home directory, and its copy commands succeed again over an existing install, putting every skill in `~/.claude/skills` and `~/.agents/skills` (the test replaces `git clone` with a local copy). It also checks the CPA thresholds and the NMEA parser over every combination of a fixed input grid.

## Development environment

`flake.nix` (pinned by `flake.lock`) provides Python 3, GNU Make and CA certificates. `make prove` runs the unit tests and CLI smoke checks.

## Quality & Outcome-Weighted Growth Metric (`maritime_skills_score`, 0-100)

`tools/jinni_growth.py` outputs a single finite float on the final line of stdout plus `__JINNI_METRICS__`:

- **35 pts** product & catalog quality: passing deterministic tests (`10`), verified skills (`15`), live ecosystem links (`5`), complete docs (`5`).
- **45 pts** real GitHub adoption & traffic (log-scaled): stars (`25`, target 100), forks + watchers (`10`, target 30), 14d views & clones (`10`, target 300).
- **20 pts** ecosystem pull-through (log-scaled): `korsar.ai` 7d unique visitors via Umami (`10`, target 250) and `KorsarAi` Hugging Face downloads/likes (`10`, target 5,000).

Daily iterations improve the product and adoption by making skills dramatically easier to install and run, showing clear concrete outputs, adding genuinely useful maritime capabilities, and fixing real edge cases.
