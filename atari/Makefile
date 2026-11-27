CSC ?= csc
PYTHON ?= python3

all: tetris-atari.xex

build-game: compiler.scm build-game.scm
	$(CSC) build-game.scm -o build-game

compiler-tests: compiler.scm compiler-tests.scm
	$(CSC) compiler-tests.scm -o compiler-tests

tetris-atari.xex: build-game hw-lib.scm tetris-atari.scm
	./build-game hw-lib.scm tetris-atari.scm tetris-atari.xex

test: compiler-tests build-game
	./compiler-tests
	$(PYTHON) tests/run_semantic_tests.py

test-emulator: build-game
	$(PYTHON) tests/run_game_tests.py
	$(PYTHON) tests/run_hw_tests.py

test-mutation: build-game compiler-tests
	$(PYTHON) tests/run_mutation_tests.py

clean:
	rm -f build-game compiler-tests test-out.xex tetris-atari.xex
	rm -rf tests/tmp tests/__pycache__

.PHONY: all test test-emulator test-mutation clean
