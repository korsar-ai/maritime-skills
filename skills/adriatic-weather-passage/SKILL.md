---
name: adriatic-weather-passage
description: Generate a live Adriatic marine weather, Bora/Jugo wind-risk, and sea-state passage brief using real Open-Meteo marine forecasts and map.korsar.ai. Use when planning a passage, checking Croatia/Adriatic weather, or assessing anchorage shelter.
---

# Adriatic Weather & Passage Brief

Use this skill whenever a skipper, navigator, or maritime agent needs a live sea-state and wind-regime brief for the Adriatic Sea.

## When to Use
- Planning a coastal or island passage in Croatia / the Adriatic (Split, Zadar, Rijeka, Rovinj, Pula, Hvar, Vis, Korčula, Dubrovnik, Šibenik, Kornati, Kvarner) or any custom `lat,lon`.
- Checking Bora (NE), Jugo (SE), or Maestral (NW) wind gusts and significant wave height before departure.

## Command

Paths are relative to this skill's folder (the one holding this `SKILL.md`); from elsewhere, prefix them with that folder.

```bash
python3 scripts/passage_brief.py --place split --hours 24
# Or custom coordinates:
python3 scripts/passage_brief.py --lat 43.5081 --lon 16.4402 --hours 24
```

## Output Rules
- The brief covers from the current hour (UTC) to the first full hour at or after now + `--hours`.
- Always report peak wind and gusts in **knots (kt)**, wave height in **meters (m)**, and period in **seconds (s)**.
- Flag `NO-GO` if gusts ≥ 34 kt (gale / strong Bora) or significant wave height ≥ 2.5 m; `CAUTION` if gusts ≥ 22 kt, sustained wind ≥ 18 kt or wave height ≥ 1.25 m.
- Exit status 2 means **no verdict** (bad position or `--hours` outside 1-120, network failure, or missing or incomplete forecast data). Never report it as `GO`.
- Always include the live interactive chart link (`https://map.korsar.ai/`) and remind the skipper to cross-check official DHMZ / VHF marine warnings before departure.
