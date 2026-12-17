.PHONY: prove test e2e iteration automation

prove: test e2e

test:
	python3 -m unittest discover -s tests -v

e2e:
	python3 skills/colregs-verifier/scripts/colregs.py --own power --target power --relative-bearing 45 --json
	python3 skills/anchorage-scope-swing/scripts/anchorage.py --depth-m 7 --loa-m 12 --wind-kt 18 --bottom sand --hazard-dist-m 70 --json
	python3 skills/ais-cpa-tcpa/scripts/cpa.py --own-lat 43.5 --own-lon 16.4 --own-sog 8 --own-cog 0 --tgt-lat 43.5333 --tgt-lon 16.4 --tgt-sog 10 --tgt-cog 180 --json
	python3 skills/nmea-signalk-debug/scripts/nmea_debug.py --pgn 130306
	python3 skills/radar-thermal-horizon/scripts/horizon.py --sensor-height-m 4.5 --target-height-m 1.5 --json

iteration:
	python3 tools/jinni_growth.py

automation: iteration
