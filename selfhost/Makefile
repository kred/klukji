PYTHON ?= python3
CSC ?= csi

all: stage1 native-source

stage1:
	cd ../atari && ./build-game tests/empty.scm ../selfhost/bcomp.scm ../selfhost/bcomp-stage1.xex

self-source: stage1
	cd ../selfhost && $(PYTHON) rename_long.py bcomp.scm bcomp-self.scm
	cd ../selfhost && $(PYTHON) minify.py bcomp-self.scm bcomp-self.min.scm

native-source:
	cd ../atari && $(CSC) -s ../selfhost/expand-native.scm
	cd ../selfhost && $(PYTHON) make-native.py tetris-expanded.scm tetris-native.scm

clean:
	rm -rf .work bcomp-stage1.xex bcomp-self.scm bcomp-self.min.scm
	rm -f tetris-expanded.scm tetris-native.scm.map
