.PHONY: all build run test test-emulator test-mutation test-all dist clean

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

# Build the distributable XEX and copy it to dist/.
dist: build
	mkdir -p dist
	cp atari/tetris-atari.xex dist/tetris-atari.xex
	cd dist && shasum -a 256 tetris-atari.xex > SHA256SUMS

clean:
	$(MAKE) -C atari clean
