# SPEC — `korsar-ai/maritime-skills`

## Purpose & Product-First Principle

Provide an open-source, zero-dependency catalog of Agent Skills (`SKILL.md` + Python 3 stdlib CLI tools) for maritime navigation, safety verification, weather passage briefs, and marine bus debugging.

Growth is **product-first**: earn stars, forks, and usage by making every skill immediately useful, accurate, and effortless to run in one command — showcase ease of use and concrete real-world results rather than marketing fluff.

## Structure

- `skills/<skill-name>/SKILL.md` — YAML frontmatter (`name`, `description`) and concise agent instructions invoking the bundled CLI.
- `skills/<skill-name>/scripts/*.py` — Pure Python 3 stdlib CLI tools supporting `--help` and `--json` output.
- `tests/test_skills.py` — Deterministic unit, geometry, checksum, and metadata validation tests (`make test`, `make e2e`, `make prove`).
- `tools/jinni_growth.py` — Daily verification and adoption telemetry loop (`make iteration`).

## Skills catalog

10+ verified skills covering Adriatic weather passage briefs, COLREGs verification, anchorage scope & swing clearance, AIS CPA/TCPA, NMEA 2000/Signal K decoding, radar/thermal horizon, tide rule of twelfths, dead reckoning, fuel endurance, and vertical-angle distance off. All calculators reject invalid or non-finite inputs cleanly, emit finite JSON, and enforce frontmatter `name:` matching their directory.

## Quality & Outcome-Weighted Growth Metric (`maritime_skills_score`, 0-100)

`tools/jinni_growth.py` outputs a single finite float on the final line of stdout plus `__JINNI_METRICS__`:

- **35 pts** product & catalog quality: passing deterministic tests (`10`), verified skills (`15`), live ecosystem links (`5`), complete docs (`5`).
- **45 pts** real GitHub adoption & traffic (log-scaled): stars (`25`, target 100), forks + watchers (`10`, target 30), 14d views & clones (`10`, target 300).
- **20 pts** ecosystem pull-through (log-scaled): `korsar.ai` 7d unique visitors via Umami (`10`, target 250) and `KorsarAi` Hugging Face downloads/likes (`10`, target 5,000).

Daily iterations improve the product and adoption by making skills dramatically easier to install and run, showing clear concrete outputs, adding genuinely useful maritime capabilities, and fixing real edge cases.
