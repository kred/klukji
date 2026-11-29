;;; overlay-trampoline.scm -- two-way resident/bank-2 call path.
;;; Resident trampolines switch banks, push a return stub in RTS order
;;; (address minus one, high byte first), jump through $04/$05, and restore
;;; the caller bank.  The overlay calls a resident routine at $0600.

(define (bank2-on) (poke 54017 (bor (band (peek 54017) 207) 8)) (return 0))
(define (bank2-off) (poke 54017 (bor (band (peek 54017) 195) 48)) (return 0))

;; Resident call trampoline at $0500.
(poke 1280 173) (poke 1281 1) (poke 1282 211) (poke 1283 41) (poke 1284 207) (poke 1285 9) (poke 1286 8) (poke 1287 141) (poke 1288 1) (poke 1289 211) (poke 1290 169) (poke 1291 5) (poke 1292 72) (poke 1293 169) (poke 1294 18) (poke 1295 72) (poke 1296 108) (poke 1297 4) (poke 1298 0) (poke 1299 173) (poke 1300 1) (poke 1301 211) (poke 1302 41) (poke 1303 195) (poke 1304 9) (poke 1305 48) (poke 1306 141) (poke 1307 1) (poke 1308 211) (poke 1309 96)
;; Overlay return trampoline at $0540.
(poke 1344 173) (poke 1345 1) (poke 1346 211) (poke 1347 41) (poke 1348 195) (poke 1349 9) (poke 1350 48) (poke 1351 141) (poke 1352 1) (poke 1353 211) (poke 1354 169) (poke 1355 5) (poke 1356 72) (poke 1357 169) (poke 1358 82) (poke 1359 72) (poke 1360 108) (poke 1361 4) (poke 1362 0) (poke 1363 173) (poke 1364 1) (poke 1365 211) (poke 1366 41) (poke 1367 207) (poke 1368 9) (poke 1369 8) (poke 1370 141) (poke 1371 1) (poke 1372 211) (poke 1373 96)

(call bank2-on)
(poke 16384 169) (poke 16385 0) (poke 16386 133) (poke 16387 4) (poke 16388 169) (poke 16389 6) (poke 16390 133) (poke 16391 5) (poke 16392 32) (poke 16393 64) (poke 16394 5) (poke 16395 173) (poke 16396 16) (poke 16397 6) (poke 16398 141) (poke 16399 17) (poke 16400 6) (poke 16401 96)
(call bank2-off)

;; Resident target routine: INC $0610; RTS.
(poke 1536 238) (poke 1537 16) (poke 1538 6) (poke 1539 96)

(poke 1552 10)
(poke 4 0) (poke 5 64)
(jsr 1280)
(poke 1554 (peek 1553))
(label DONE) (goto DONE)
