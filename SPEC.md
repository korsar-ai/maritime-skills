# SPEC — `korsar-ai/maritime-skills`

## Purpose

Provide an open-source, zero-dependency catalog of Agent Skills (`SKILL.md` + Python 3 stdlib CLI tools) for maritime navigation, safety verification, weather passage briefs, and marine bus debugging.

## Structure

- `skills/<skill-name>/SKILL.md` — YAML frontmatter (`name`, `description`) and concise agent instructions invoking the bundled CLI.
- `skills/<skill-name>/scripts/*.py` — Pure Python 3 stdlib CLI tools supporting `--help` and `--json` output.
- `tests/test_skills.py` — Deterministic unit, geometry, checksum, and metadata validation tests (`make test`, `make e2e`, `make prove`).
- `tools/jinni_growth.py` — Daily verification and adoption telemetry loop (`make iteration`).

## Quality & Growth Metric (`maritime_skills_score`)

`tools/jinni_growth.py` outputs a single finite float on the final line of stdout:

- `40` pts: full deterministic unit test suite passes
- up to `30` pts: `3` pts per valid, tested skill (capped at 10 skills)
- `15` pts: live HTTP health of ecosystem links (`https://map.korsar.ai`, `https://korsar.ai/sentinel`)
- `15` pts: complete documentation (`README.md`, `SPEC.md`, `LICENSE`)
- `+ 5 * stars + 10 * forks`: live GitHub adoption multiplier

Daily iterations improve the score by adding verified maritime skills with tests, sharpening documentation/examples, fixing edge-case bugs, and validating ecosystem links.
