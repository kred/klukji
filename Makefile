.PHONY: all build run scribe run-scribe scribe2 run-scribe2 abacus run-abacus easel run-easel test test-emulator test-mutation test-scribe test-scribe-dos test-scribe2 test-scribe2-dos test-abacus test-abacus-dos test-easel test-real-apps test-real-k0-apps test-all dist clean k0 k0-tetris

all: build

build:
	$(MAKE) -C atari

run: build
	atari800 -xl -nobasic -run atari/tetris-atari.xex

scribe: build
	$(MAKE) -C atari scribe.com

run-scribe: scribe
	atari800 -xl -nobasic -run atari/scribe.com

scribe2: build
	$(MAKE) -C atari scribe2.com

run-scribe2: scribe2
	atari800 -xl -nobasic -run atari/scribe2.com

abacus: build
	$(MAKE) -C atari abacus.com

run-abacus: abacus
	atari800 -xl -nobasic -run atari/abacus.com

easel: build
	$(MAKE) -C atari easel.com

run-easel: easel
	atari800 -xl -nobasic -run atari/easel.com

test:
	$(MAKE) -C atari test

test-emulator:
	$(MAKE) -C atari test-emulator

test-scribe:
	$(MAKE) -C atari test-scribe

test-scribe-dos:
	$(MAKE) -C atari test-scribe-dos

test-scribe2:
	$(MAKE) -C atari test-scribe2

test-scribe2-dos:
	$(MAKE) -C atari test-scribe2-dos

test-abacus:
	$(MAKE) -C atari test-abacus

test-abacus-dos:
	$(MAKE) -C atari test-abacus-dos

test-easel:
	$(MAKE) -C atari test-easel

test-real-apps:
	$(MAKE) -C atari test-real-apps

test-real-k0-apps:
	$(MAKE) -C atari test-real-k0-apps

test-mutation:
	$(MAKE) -C atari test-mutation

test-all: test test-emulator test-mutation test-scribe test-scribe2 test-abacus test-easel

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
