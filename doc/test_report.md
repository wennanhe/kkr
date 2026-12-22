# Elevator System Simulation — End-to-End Test Report

| Item | Value |
|---|---|
| Scope | Black-box tests of the complete program, run the same way a user runs it |
| Build under test | Current code with the package in `src/elevator_sim` |
| Environment | Python 3.10.12 (same version as the project `.venv`), Linux x86_64 |
| Date | 2026-12-15 |
| Result | **43 / 43 cases passed.** No defects found; 1 minor observation (§6) |

---

## 1. Purpose and Approach

The unit, scenario, and randomized tests (549, `tests/`) exercise the code in-process. This report covers the **end-to-end** level: does the program behave correctly when used exactly as delivered?

For every case the runner:

1. **Writes a request file** to `e2e/inputs/<case>.csv` (or uses one of the shipped files in `data/`).
2. **Runs the real command** in a separate process:
   `python -m elevator_sim --input ... --elevators ... --floors ... --capacity ... --algorithm ... --output-dir e2e/outputs/<case>`
3. **Checks the observable results only**: exit code, terminal output (stdout/stderr), and the three CSV files. Expected values were worked out by hand from the confirmed rules, before running.
4. **Runs an independent consistency checker** (`e2e/check_outputs.py`) on every successful run. It reads only the input file and the output CSVs, never the simulator's code or objects, and verifies:
   - the position log has one row per tick from `T=0`, all cars start at floor 1, floors stay within 1..N, and no car moves more than one floor per tick;
   - for every passenger: `wait = pickup − request`, `travel = dropoff − pickup`, `total = dropoff − request`, and `wait + travel = total`;
   - the assigned car is **at the passenger's origin floor at the pickup tick and at the destination floor at the drop-off tick** (cross-checking the stats file against the position log and the input);
   - travel time equals the floor distance (no detours while a passenger is on board);
   - on-board passengers never exceed capacity at any tick, reconstructed from pickup/drop-off times;
   - the last log row is the tick of the final drop-off;
   - every input row is accounted for: completed + rejected = rows in the file.

**Checker self-test.** The output of a real run was deliberately corrupted in six ways (pickup time off by one, wrong elevator, a car jumping two floors, a missing passenger, an extra log row, passengers moved onto one car); the checker caught all six.

**Reproduce:** `python e2e/run_e2e.py` (inputs in `e2e/inputs/`, outputs in `e2e/outputs/<case>/`).

---

## 2. Summary

| Category | Cases | Passed | What is covered |
|---|---:|---:|---|
| A. Functional behavior | 15 | 15 | Exact timelines for all routing rules; each algorithm's choice of car; edge-size buildings |
| B. Input validation | 3 | 3 | Every row-level rejection reason; Excel-style files; all rows invalid |
| C. Startup and usage errors | 10 | 10 | Invalid files, invalid configuration, command-line misuse |
| D. Safety guard | 3 | 3 | Max-tick limit, its documented limitation, and the workaround |
| E. Traffic, load, determinism | 12 | 12 | 3 traffic profiles × 3 algorithms, overload, repeatability, usability |
| **Total** | **43** | **43** | |

All 31 runs that complete normally also passed the independent checker. Each case takes 0.05–0.25 s.

---

## 3. Functional Cases (A)

Expected values are `(request, pickup, dropoff)` per passenger, computed by hand from the confirmed rules.

| ID | Scenario | Setup | Expected | Result |
|---|---|---|---|---|
| A01 | PDF sample, Round Robin | 3 cars, 60 floors, cap 8 | p1 (0,0,50), p2 (0,0,36), p3 (10,29,48); cars E1, E2, E3 | Pass |
| A02 | PDF sample, Nearest Car | same | same times; cars E1, E1, E2 (p3 goes to idle E2 at cost 19 instead of E1 at cost 71) | Pass |
| A03 | PDF sample, Zone-based | same | same times; cars E3, E2, E1 (destination zones 41–60, 21–40, 1–20) | Pass |
| A04 | Same-tick pickup | idle car at floor 1, request 1→10 at T=0 | (0,0,9), wait 0 | Pass |
| A05 | Turnaround | request 5→1 at T=0 | (0,4,8): boards on the arrival tick, no extra tick | Pass |
| A06 | Capacity reservation (A/B/C) | cap 2; A, B 10→12, C 1→5 at T=0 | A, B (0,9,11); C (0,23,27) | Pass |
| A07 | Opposite-direction passenger | a 1→10 at T=0; b 5→2 at T=1 | a (0,0,9); b (1,14,17): car passes floor 5 going up, serves b after reversing | Pass |
| A08 | Intermediate same-direction pickup | a 1→10 at T=0; b 5→8 at T=1 | a (0,0,9) unchanged; b (1,4,7) | Pass |
| A09 | Idle gap | one request at T=5 | log rows T=0..7, car at floor 1 for T=0..5; (5,5,7) | Pass |
| A10 | FIFO, capacity 1 | a, b, c 1→3 at T=0 | (0,0,2), (0,5,7), (0,10,12): served in input order | Pass |
| A11 | Round Robin cycling | 6 requests at T=0, 3 cars | cars 1,2,3,1,2,3 | Pass |
| A12 | Zone-based by destination | 3 cars, 30 floors | dest 5→E1, 15→E2, 25→E3, 30→12 goes to E2, 20→1 goes to E1 | Pass |
| A13 | Nearest Car by position and direction | 2 cars; a 1→20 at T=0; b 12→15 and c 2→1 at T=10 | b joins E1 on its way up (cost 1), c goes to idle E2 (cost 1 vs 27); a (0,0,19), b (10,11,14), c (10,11,12) | Pass |
| A14 | Minimal building | 2 floors, cap 1 | u (0,0,1), d (0,2,3), u2 (1,4,5): capacity freed at T is assignable at T+1 | Pass |
| A15 | More cars than floors | Zone-based, 10 cars, 5 floors | E1..E5 own one floor each; E6..E10 have no zone; dest 5→E5, 3→E3, 1→E1 | Pass |

---

## 4. Validation and Error Cases (B, C, D)

### B01 — ten kinds of invalid rows in one file (10 floors)

The program accepted the 3 valid rows, served them, and wrote every rejection with its original fields and the exact expected reason:

| Line | Row | Reason reported |
|---:|---|---|
| 3 | `0,a,1` | expected 4 columns, got 3 |
| 4 | `0,,1,5` | empty passenger id |
| 5 | `x,b,1,5` | time is not an integer |
| 6 | `-1,c,1,5` | negative request time |
| 7 | `0,d,0,5` | source/dest floor out of range 1..10 |
| 8 | `0,e,3,3` | source equals destination |
| 9 | `0,ok1,2,6` | duplicate passenger id (first seen on line 2) |
| 11 | `1,f,1,5` | request time 1 earlier than previous accepted time 2 |
| 12 | `20000,g,1,5` | request time 20000 exceeds max ticks 10000 |
| 14 | `0,h,1,5,extra` | expected 4 columns, got 5 |

Terminal: `Rows read: 13 | Accepted: 3 | Rejected: 10`, with the first five reasons listed.

- **B02 (Excel-style file):** UTF-8 BOM, Windows line endings, and a blank line in the middle. Both rows were accepted, with times (0,0,4) and (2,4,8).
- **B03 (all rows invalid):** exit 0, statistics shown as `N/A`, position log contains only `T=0`, rejected CSV lists both rows.

### C — startup and usage errors

| ID | Input | Exit | Message (stderr) |
|---|---|---:|---|
| C01 | 0-byte file | 1 | `request file is empty` |
| C02 | header only | 1 | `request file has a header but no data rows` |
| C03 | header `t,id,from,to` | 1 | `invalid header ... expected 'time,id,source,dest', got 't,id,from,to'` |
| C04 | file does not exist | 1 | `request file not found` |
| C05 | `--floors 1` | 1 | `floor count must be >= 2, got 1` |
| C06 | `--elevators 0` | 1 | `elevator count must be >= 1, got 0` |
| C07 | `--capacity 0` | 1 | `capacity must be >= 1, got 0` |
| C08 | `--algorithm FASTEST` | 1 | `unsupported algorithm 'FASTEST'; choose one of ROUND_ROBIN, NEAREST_CAR, ZONE_BASED` |
| C09 | `--elevators three` | 2 | `argument --elevators: invalid int value: 'three'` |
| C10 | `--capacity` missing | 2 | `the following arguments are required: --capacity` |

Every error is one clear line with no stack trace; the simulation does not start and no output folder is created.

### D — max-tick safety guard

| ID | Scenario | Expected | Result |
|---|---|---|---|
| D01 | PDF sample with `--max-ticks 20` | exit 3; message names the limit and 3 unfinished passengers; partial position log T=0..20 kept; no passenger stats file | Pass |
| D02 | One request at T=9990 needing 29 floors, default limit 10,000 | exit 3: the run cannot finish before the limit (documented limitation) | Pass |
| D03 | Same input with `--max-ticks 20000` | completes: (9990, 9990, 10019) | Pass |

---

## 5. Traffic, Load, and Determinism (E)

### E01–E09: realistic traffic

4 cars, 30 floors, capacity 8, 300 requests over 600 ticks (`data/*.csv`). All nine runs completed every passenger and passed the independent checker.

| Traffic | Algorithm | Avg total | Max total | Avg wait | Max wait | Avg travel |
|---|---|---:|---:|---:|---:|---:|
| Up-peak | Round Robin | 40.36 | 85 | 25.82 | 56 | 14.54 |
| | Nearest Car | **28.89** | **58** | **14.35** | **38** | 14.54 |
| | Zone-based | 34.87 | 86 | 20.33 | 57 | 14.54 |
| Down-peak | Round Robin | 39.64 | 81 | 25.10 | 59 | 14.54 |
| | Nearest Car | **27.72** | 79 | **13.18** | 56 | 14.54 |
| | Zone-based | 36.35 | **73** | 21.80 | **52** | 14.54 |
| Mixed | Round Robin | 41.06 | 81 | 27.42 | 57 | 13.63 |
| | Nearest Car | **24.67** | **67** | **11.04** | **51** | 13.63 |
| | Zone-based | 35.60 | 83 | 21.97 | 57 | 13.63 |

The checker confirmed for every passenger that travel time equals the floor distance, which is why the travel column is identical across algorithms: all differences come from wait time.

### E10–E12: overload, determinism, usability

- **Overload (E10):** 2,000 passengers in 100 ticks with 4 cars × 4 seats. All were delivered (end T=2,883), capacity was never exceeded, and the run took 0.16 s. Waits are long (average 1,377 ticks) because demand far exceeds capacity, not because of a fault.
- **Determinism (E11):** two identical runs produced byte-identical output files.
- **Usability (E12):** a lower-case algorithm name and a non-existent nested output folder both work.

---

## 6. Findings

**Defects:** none. All 43 cases behaved as specified in the requirements and design documents.

**Fixed after this test round (found in scenario review):** when several requests arrived in the same tick and all cars were idle at the same floor, Nearest Car sent every request to E1, because a car assigned earlier in that tick still looked idle (five passengers going to the lobby: average total 48, worse than Round Robin's 40). The cost estimate now treats such a car as already moving in the direction it is about to take (average total 34). A unit test was added. All tests were re-run (549 unit tests, 43/43 end-to-end); the traffic results in §5 are unchanged, and the overload numbers (E10) above are from the re-run.

**Minor observation (no change made):**

- **O-1. Extra columns are not kept in the rejected-requests CSV.** For a row with more than four fields (B01, line 14: `0,h,1,5,extra`), the CSV keeps the first four fields and the reason `expected 4 columns, got 5`, but the extra value `extra` itself is not shown. The row is still correctly identified by its line number. Possible improvement: add a `raw_line` column with the original text. Low priority.

---

## 7. Limitations of This Test Round

- The suite ran on Linux (Python 3.10.12); on Windows the program was run manually with the PDF sample.
- Traffic results use one seed per profile: they show the ranking, not statistically precise numbers.
- Expected timelines were computed by hand from the confirmed rules, so they test conformance to the specification, not whether the specification is the best policy.

## 8. Conclusion

All 43 cases pass: the program behaves as specified when run exactly as a reviewer will run it. No defects were found; the only suggestion (O-1) is optional.
