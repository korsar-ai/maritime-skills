.PHONY: prove test e2e iteration automation

prove: test e2e

test:
	python3 -m unittest discover -s tests -v

e2e:
	python3 skills/colregs-verifier/scripts/colregs.py --own power --target power --relative-bearing 45 --json
	python3 skills/colregs-verifier/scripts/colregs.py --own power --target power --relative-bearing 315 --not-in-sight --json
	python3 skills/colregs-verifier/scripts/colregs.py --own power --target cbd --relative-bearing 315 --json
	python3 skills/anchorage-scope-swing/scripts/anchorage.py --depth-m 7 --loa-m 12 --wind-kt 18 --bottom sand --hazard-dist-m 70 --json
	python3 skills/ais-cpa-tcpa/scripts/cpa.py --own-lat 43.5 --own-lon 16.4 --own-sog 8 --own-cog 0 --tgt-lat 43.5333 --tgt-lon 16.4 --tgt-sog 10 --tgt-cog 180 --json
	python3 skills/nmea-signalk-debug/scripts/nmea_debug.py --pgn 130306
	python3 skills/nmea-signalk-debug/scripts/nmea_debug.py --nmea '$$GPGGA,123519,4330.486,N,01626.412,E,1,08,0.9,2.4,M,43.9,M,,*4C'
	python3 skills/radar-thermal-horizon/scripts/horizon.py --sensor-height-m 4.5 --target-height-m 1.5 --json
	python3 skills/tide-rule-of-twelfths/scripts/tide.py --low-water-m 0.5 --high-water-m 3.5 --elapsed-h 3 --json
	python3 skills/dead-reckoning-fix/scripts/dr.py --lat 43 --lon 16 --course-deg 0 --speed-kt 6 --hours 10 --json
	python3 skills/fuel-range-endurance/scripts/fuel.py --fuel 100 --burn-per-h 10 --speed-kt 6 --json
	python3 skills/distance-off-dip/scripts/dist_off.py --object-height-m 30 --vertical-angle-deg 1 --eye-height-m 4 --json

iteration:
	python3 tools/jinni_growth.py

automation: iteration
