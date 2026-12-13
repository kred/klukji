CSC ?= csc
PYTHON ?= python3

all: tetris-atari.xex scribe.com abacus.com easel.com

build-game: compiler.scm build-game.scm
	$(CSC) build-game.scm -o build-game

compiler-tests: compiler.scm compiler-tests.scm
	$(CSC) compiler-tests.scm -o compiler-tests

tetris-atari.xex: build-game hw-lib.scm tetris-atari.scm
	./build-game hw-lib.scm tetris-atari.scm tetris-atari.xex

scribe.com: build-game hw-lib.scm text-lib.scm scribe.scm
	./build-game -l 23936 hw-lib.scm text-lib.scm scribe.scm scribe.com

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

test-abacus: build-game
	$(PYTHON) tests/run_abacus_tests.py

test-abacus-dos: build-game
	$(PYTHON) tests/run_abacus_dos.py

test-easel: build-game
	$(PYTHON) tests/run_easel_tests.py

clean:
	rm -f build-game compiler-tests test-out.xex tetris-atari.xex scribe.com abacus.com easel.com
	rm -rf tests/tmp tests/__pycache__

.PHONY: all test test-emulator test-mutation test-scribe test-scribe-dos test-abacus test-abacus-dos test-easel clean
