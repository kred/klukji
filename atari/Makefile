CSC ?= csc
PYTHON ?= python3

all: tetris-atari.xex scribe.com scribe2.com abacus.com easel.com

build-game: compiler.scm build-game.scm
	$(CSC) build-game.scm -o build-game

compiler-tests: compiler.scm compiler-tests.scm
	$(CSC) compiler-tests.scm -o compiler-tests

tetris-atari.xex: build-game hw-lib.scm tetris-atari.scm
	./build-game hw-lib.scm tetris-atari.scm tetris-atari.xex

scribe.com: build-game hw-lib.scm text-lib.scm scribe.scm
	./build-game -l 23936 hw-lib.scm text-lib.scm scribe.scm scribe.com

scribe2.com: build-game hw-lib.scm text-lib.scm font5x8.scm scribe2.scm
	KLUKJI_ABS_BASE=39168 ./build-game -l 23936 -a 40448 hw-lib.scm text-lib.scm font5x8.scm scribe2.scm scribe2.com

abacus.com: build-game hw-lib.scm text-lib.scm abacus.scm
	./build-game -l 28928 hw-lib.scm text-lib.scm abacus.scm abacus.com

easel.com: build-game hw-lib.scm text-lib.scm easel.scm
	KLUKJI_ABS_BASE=32256 ./build-game -l 28672 hw-lib.scm text-lib.scm easel.scm easel.com

test: compiler-tests build-game
	./compiler-tests
	$(PYTHON) tests/run_semantic_tests.py

test-emulator: build-game
	$(PYTHON) tests/run_game_tests.py
	$(PYTHON) tests/run_hw_tests.py

test-mutation: build-game compiler-tests
	$(PYTHON) tests/run_mutation_tests.py

test-scribe: build-game
	$(PYTHON) tests/run_scribe_tests.py

test-scribe-dos: build-game
	$(PYTHON) tests/run_scribe_dos.py

test-scribe2: build-game
	$(PYTHON) tests/run_scribe2_tests.py

test-scribe2-dos: build-game
	$(PYTHON) tests/run_scribe2_dos.py

test-abacus: build-game
	$(PYTHON) tests/run_abacus_tests.py

test-abacus-dos: build-game
	$(PYTHON) tests/run_abacus_dos.py

test-easel: build-game
	$(PYTHON) tests/run_easel_tests.py

test-real-apps: build-game
	$(PYTHON) tests/run_real_app_tests.py

test-real-k0-apps: build-game
	$(PYTHON) tests/run_real_app_tests.py --k0

clean:
	rm -f build-game compiler-tests test-out.xex tetris-atari.xex scribe.com scribe2.com abacus.com easel.com
	rm -rf tests/tmp tests/__pycache__

.PHONY: all test test-emulator test-mutation test-scribe test-scribe-dos test-scribe2 test-scribe2-dos test-abacus test-abacus-dos test-easel test-real-apps test-real-k0-apps clean
