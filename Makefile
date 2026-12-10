.PHONY: all build run test test-emulator test-mutation test-all dist clean k0 k0-tetris

all: build

build:
	$(MAKE) -C atari

run: build
	atari800 -xl -nobasic -run atari/tetris-atari.xex

test:
	$(MAKE) -C atari test

test-emulator:
	$(MAKE) -C atari test-emulator

test-mutation:
	$(MAKE) -C atari test-mutation

test-all: test test-emulator test-mutation

# On-target compiler (K0). Python only; the seed and overlays are checked in.
k0:
	python3 selfhost/stage1/build-k0-loader.py

# Tetris built by the on-target compiler.
k0-tetris: k0
	./selfhost/stage2/build-tetris.sh

# Build the distributable XEX and copy it to dist/.
dist: build
	mkdir -p dist
	cp atari/tetris-atari.xex dist/tetris-atari.xex
	cd dist && shasum -a 256 tetris-atari.xex > SHA256SUMS

clean:
	$(MAKE) -C atari clean
