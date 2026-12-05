PYTHON ?= python3
CSC ?= csi

all: stage1 native-source

stage1:
	cd ../atari && ./build-game -l 40960 tests/empty.scm ../selfhost/bcomp.scm ../selfhost/bcomp-stage1.xex

self-source: stage1
	cd ../selfhost && $(PYTHON) rename_long.py bcomp.scm bcomp-self.scm
	cd ../selfhost && $(PYTHON) minify.py bcomp-self.scm bcomp-self.min.scm

stage2: stage1 self-source
	cd ../selfhost && $(PYTHON) emu-bcomp.py bcomp-stage1.xex bcomp-self.min.scm .partition-stage2.xex

native-source:
	cd ../atari && $(CSC) -s ../selfhost/expand-native.scm
	cd ../selfhost && $(PYTHON) make-native.py tetris-expanded.scm tetris-native.scm

overlay-demo: stage1
	cd ../selfhost && $(PYTHON) emu-bcomp.py bcomp-stage1.xex overlay-demo.scm overlay-demo.xex
	cd ../selfhost && $(PYTHON) emu-bcomp.py bcomp-stage1.xex overlay-trampoline.scm overlay-trampoline.xex

test-overlay: overlay-demo
	cd ../selfhost && $(PYTHON) test-overlay.py

native-runtime: stage1
	cd ../selfhost && $(PYTHON) test-runtime.py

test-runtime: native-runtime

partition-demo: stage1
	cd ../selfhost && $(PYTHON) partition.py bcomp-stage1.xex partition-demo.scm inc,twice-inc,branchy partition-demo.xex

test-partition: partition-demo
	cd ../selfhost && $(PYTHON) test-partition.py

test-partition-cross: stage1
	cd ../selfhost && $(PYTHON) test-partition-cross.py

test-partition-pass: stage2
	cd ../selfhost && $(PYTHON) test-partition-pass.py

test-fixup-passes: stage1
	cd ../selfhost && $(PYTHON) test-fixup-passes.py

test-invert-branch: stage1
	cd ../selfhost && $(PYTHON) test-invert-branch.py

test-cond-branch: stage1
	cd ../selfhost && $(PYTHON) test-cond-branch.py

test-symbols: stage1
	cd ../selfhost && $(PYTHON) test-symbols.py

test-word-eq: stage1
	cd ../selfhost && $(PYTHON) test-word-eq.py

test-ast: stage1
	cd ../selfhost && $(PYTHON) test-ast.py

test-reader: stage1
	cd ../selfhost && $(PYTHON) test-reader.py

test-reader-dos: stage1
	cd ../selfhost && $(PYTHON) test-reader-dos.py

test-reader-stream: stage1
	cd ../selfhost && $(PYTHON) test-reader-stream.py

test-reader-ext: stage1
	cd ../selfhost && $(PYTHON) test-reader-ext.py

test-expand-cond: stage1
	cd ../selfhost && $(PYTHON) test-expand-cond.py

test-expand-quote: stage1
	cd ../selfhost && $(PYTHON) test-expand-quote.py

test-dos-output: stage1
	cd ../selfhost && $(PYTHON) test-dos-output.py

test-emit: stage1
	cd ../selfhost && $(PYTHON) test-emit.py

test-higher-order: stage1
	cd ../selfhost && $(PYTHON) test-higher-order.py

test-closure: stage1
	cd ../selfhost && $(PYTHON) test-closure.py

test-integration: stage1
	cd ../selfhost && $(PYTHON) test-integration.py

test-native-front: stage1
	cd ../selfhost && $(PYTHON) test-native-front.py

test-full-front: stage1
	cd ../selfhost && $(PYTHON) test-full-front.py

test-word-scheme:
	cd ../selfhost && $(PYTHON) test-word-scheme.py

test-word-scheme-overlay:
	cd ../selfhost && $(PYTHON) test-word-scheme-overlay.py

test-cond-overlay:
	cd ../selfhost && $(PYTHON) test-cond-overlay.py

test-word-overlay-selfhost:
	cd ../selfhost && $(PYTHON) test-word-overlay-selfhost.py

test-fixup-position-hw:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-fixup-position-hw.py

test-fixup-portable:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-fixup-portable.py

test-label-portable:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-label-portable.py

test-alist-portable:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-alist-portable.py
test-vector-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-vector-pass.py
test-symbol-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-symbol-pass.py
test-offsets-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-offsets-pass.py
test-entry-map-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-entry-map-pass.py
test-decode-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-decode-pass.py
test-decode-full-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-decode-full-pass.py
test-case-compare-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-case-compare-pass.py
test-cr-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-cr-pass.py
test-qq-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-qq-pass.py
test-map-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-map-pass.py
test-map-general-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-map-general-pass.py
test-compact-budget:
	cd ../selfhost && $(PYTHON) test-compact-budget.py
test-cold-overlay:
	cd ../selfhost && $(PYTHON) test-cold-overlay.py
test-cold-overlay-selfhost:
	cd ../selfhost && $(PYTHON) test-cold-overlay-selfhost.py
test-named-let-desugar:
	cd ../selfhost && $(PYTHON) test-named-let-desugar.py
test-runtime-layers:
	cd ../selfhost && $(PYTHON) test-runtime-layers.py
test-scoped-atari: test-runtime-layers test-cold-overlay-selfhost
	@echo "scoped-atari: core subset and overlay self-host verified"
test-lowered-main:
	cd ../selfhost && $(PYTHON) test-lowered-main.py
test-word-let: stage1
	cd ../selfhost && $(PYTHON) test-word-let.py
test-filter-list-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-filter-list-pass.py
test-sym-inject-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-sym-inject-pass.py
test-infer-coerce-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-infer-coerce-pass.py
test-first-class-many-pass:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-first-class-many-pass.py

test-label-position-hw:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-label-position-hw.py

test-fixup-resolvers-hw:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-fixup-resolvers-hw.py

test-two-bank: stage1
	cd ../selfhost && $(PYTHON) test-two-bank.py

test-page-fixed: stage1
	cd ../selfhost && $(PYTHON) test-page-fixed.py

test-named-let: stage1
	cd ../selfhost && $(PYTHON) test-named-let.py

test-closures:
	cd ../atari && $(MAKE) build-game
	cd ../selfhost && $(PYTHON) test-closures.py

test-case: stage1
	cd ../selfhost && $(PYTHON) test-case.py

clean:
	rm -rf .work bcomp-stage1.xex bcomp-self.scm bcomp-self.min.scm
	rm -f tetris-expanded.scm tetris-native.scm.map
	rm -f overlay-demo.xex overlay-trampoline.xex
	rm -f native-runtime.xex .native-runtime-build.scm
	rm -f partition-demo.xex partition-cross.xex .partition-cross.scm
	rm -f .partition-stage2.xex .partition-stage3.xex
	rm -f .partition-pass.xex .partition-stage4.xex
	rm -f .fixup-passes-build.scm .fixup-passes.xex .fixup-passes-part.xex
	rm -f .case-native.xex .case-native-part.xex
	rm -f .invert-native.scm .invert-native.map
	rm -f .invert-native.xex .invert-native-part.xex
	rm -f .cond-branch-native.scm .cond-branch-native.map
	rm -f .cond-branch-build.scm .cond-branch.xex .cond-branch-part.xex
	rm -f .symbol-build.scm .symbol.xex .symbol-part.xex
	rm -f .word-eq-test.xex
	rm -f .ast-build.scm .ast.xex .ast-part.xex
	rm -f .reader-build.scm .reader.xex .reader-part.xex
	rm -f .reader-dos-build.scm .reader-dos.xex .reader-dos.out
	rm -f .reader-stream.in .reader-stream-build.scm .reader-stream.xex
	rm -f .reader-stream-part.xex .reader-stream.out
	rm -f .reader-ext-build.scm .reader-ext.xex .reader-ext-part.xex
	rm -f .expand-cond-input.scm .expand-cond-expected.scm
	rm -f .expand-cond-native.scm .expand-cond-build.scm
	rm -f .expand-cond.xex .expand-cond-part.xex .expand-cond.out
	rm -f .expand-quote-input.scm .expand-quote-expected.scm
	rm -f .expand-quote-native.scm .expand-quote-build.scm
	rm -f .expand-quote.xex .expand-quote-part.xex .expand-quote.out
	rm -f .dos-output-build.scm .dos-output.xex .dos-output-part.xex
	rm -f .dos-output.in .dos-output.bin
	rm -f .emit-native.scm .emit-build.scm .emit.xex .emit-part.xex
	rm -f .emit-expected.scm
	rm -f .higher-order-input.scm .higher-order-native.scm
	rm -f .higher-order-build.scm .higher-order.xex .higher-order-part.xex
	rm -f .filter-list-native.scm .closure-build.scm .closure.xex .closure-part.xex
	rm -f .integration-build.scm .integration.xex .integration-part.xex
	rm -f .native-front-input.scm .native-front-expected.scm
	rm -f .native-front-build.scm .native-front.xex .native-front.xex.ovl
	rm -f .native-front.out
	rm -f .two-bank-build.scm .two-bank.xex .two-bank.xex.ovl1
	rm -f .two-bank.xex.ovl2 .two-bank.out
	rm -f .page-fixed.bin .page-fixed-build.scm .page-fixed.xex .page-fixed.out
	rm -f .named-let-native.scm .named-let-build.scm
	rm -f .named-let.xex .named-let-part.xex
	rm -f .closures-native.xex
