# Elevator System Simulation

A discrete-time simulation of a **destination-dispatch** elevator system in Python. Passengers give their origin and destination when they request an elevator; the controller assigns each passenger to a specific car. Three scheduling algorithms are implemented and selectable at startup: **Round Robin**, **Nearest Car**, and **Zone-based**.

- Requirements analysis: [`doc/requirements_analysis.md`](doc/requirements_analysis.md)
- System design: [`doc/system_design.md`](doc/system_design.md)

## How to Run

Requires Python 3.10+. The simulator uses only the standard library. The code lives in `src/`, so install the project once (editable mode, no third-party dependencies):

```bash
pip install -e .
```

Then run from the project root. One command per algorithm; each writes to its own output folder so results are not overwritten (the commands work as-is in both PowerShell and bash):

```bash
python -m elevator_sim --input data/sample_requests.csv --elevators 3 --floors 60 --capacity 8 --algorithm ROUND_ROBIN --output-dir output/round_robin
python -m elevator_sim --input data/sample_requests.csv --elevators 3 --floors 60 --capacity 8 --algorithm NEAREST_CAR --output-dir output/nearest_car
python -m elevator_sim --input data/sample_requests.csv --elevators 3 --floors 60 --capacity 8 --algorithm ZONE_BASED --output-dir output/zone_based
```

With a larger, more realistic input (300 requests, 30 floors):

```bash
python -m elevator_sim --input data/mixed.csv --elevators 4 --floors 30 --capacity 8 --algorithm ROUND_ROBIN --output-dir output/mixed_round_robin
python -m elevator_sim --input data/mixed.csv --elevators 4 --floors 30 --capacity 8 --algorithm NEAREST_CAR --output-dir output/mixed_nearest_car
python -m elevator_sim --input data/mixed.csv --elevators 4 --floors 30 --capacity 8 --algorithm ZONE_BASED --output-dir output/mixed_zone_based
```

The same command is also available as `elevator-sim ...`. To run without installing, put `src` on the Python path first: `PYTHONPATH=src python -m elevator_sim ...` (bash) or `$env:PYTHONPATH="src"; python -m elevator_sim ...` (PowerShell).

| Option | Required | Description |
|---|---|---|
| `--input` | yes | Request CSV with header `time,id,source,dest` |
| `--elevators` | yes | Number of elevators (≥ 1) |
| `--floors` | yes | Number of floors N (≥ 2), numbered 1..N |
| `--capacity` | yes | Maximum passengers per elevator (≥ 1) |
| `--algorithm` | yes | `ROUND_ROBIN`, `NEAREST_CAR`, or `ZONE_BASED` (case-insensitive) |
| `--output-dir` | no | Output directory (default `output/`) |
| `--max-ticks` | no | Safety limit on simulation time (default 10,000) |

> The PDF sample (`data/sample_requests.csv`) contains a trip to floor 51, so use `--floors 51` or more.

### Output

The terminal shows the configuration, request counts (with the first rejection reasons), min/max/average **wait**, **travel**, and **total** time, and observations (passengers served and floors travelled per elevator, longest wait, peak waiting-queue length). Three CSV files are written to the output directory:

| File | Content |
|---|---|
| `elevator_positions.csv` | `time,E1,E2,…` — one row per tick from `T=0`, positions at the start of each tick |
| `passenger_stats.csv` | Per completed passenger: request, pickup, dropoff, wait, travel, total time, elevator |
| `rejected_requests.csv` | Invalid input rows with their original fields and the rejection reason |

Exit codes: `0` success, `1` invalid configuration or unusable input file, `2` command-line usage error, `3` max-tick safety limit reached.

### Comparing Algorithms

```bash
python scripts/compare_algorithms.py --input data/mixed.csv --elevators 4 --floors 30 --capacity 8
```

More traffic can be generated reproducibly:

```bash
python scripts/generate_requests.py --profile up_peak --count 300 --floors 30 --duration 600 --seed 7 --output data/up_peak.csv
```

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest            # unit, scenario and randomized tests (no install needed)
python e2e/run_e2e.py       # 43 end-to-end tests through the real command line
```

549 tests: unit tests per module, scenario tests with exact expected timelines, and randomized stress tests (150 seeds × 3 algorithms) that check capacity, position, direction, and passenger-accounting invariants after every tick and verify that every passenger is delivered.

## How It Works

Each tick at time `T` runs these steps; only movement takes time (one floor per tick):

1. **Ingest** requests with `time == T` (no look-ahead).
2. **Assign** waiting passengers in strict FIFO order. An elevator is eligible only if it can reserve a seat; the selected algorithm picks among eligible elevators.
3. **Unload** passengers whose destination is the current floor.
4. **Update direction** (keep, reverse, become idle, or leave idle).
5. **Load** assigned passengers at this floor travelling in the car's direction.
6. **Log** positions.
7. **Check termination** (all accepted passengers delivered).
8. **Move** each car at most one floor.
9. **Advance** to `T+1`.

Routing is shared by all algorithms: each car sweeps in one direction while it has tasks ahead, then reverses (LOOK-style). The algorithms differ only in **which car** gets a passenger:

| Algorithm | Choice |
|---|---|
| Round Robin | Next eligible car in cyclic order (baseline; ignores position) |
| Nearest Car | Car with the lowest estimated ticks until it can board the passenger, following its current sweep |
| Zone-based | Floors are split evenly into one contiguous zone per car; the car whose zone contains the **destination** floor is preferred, with Nearest Car as fallback when it is full |

## Results and Observations

4 elevators, 30 floors, capacity 8, 300 requests over 600 ticks (`data/*.csv`, seed 7):

| Traffic | Algorithm | Avg total | Max total | Avg wait | Max wait |
|---|---|---:|---:|---:|---:|
| Up-peak | Round Robin | 40.36 | 85 | 25.82 | 56 |
| | Nearest Car | **28.89** | **58** | **14.35** | **38** |
| | Zone-based | 34.87 | 86 | 20.33 | 57 |
| Down-peak | Round Robin | 39.64 | 81 | 25.10 | 59 |
| | Nearest Car | **27.72** | 79 | **13.18** | 56 |
| | Zone-based | 36.35 | **73** | 21.80 | **52** |
| Mixed | Round Robin | 41.06 | 81 | 27.42 | 57 |
| | Nearest Car | **24.67** | **67** | **11.04** | **51** |
| | Zone-based | 35.60 | 83 | 21.97 | 57 |

- **Average travel time is identical across algorithms** (e.g., 14.54 for up-peak). Once a passenger boards, the car never reverses and stops cost no time, so travel time always equals the floor distance. Every difference between algorithms comes from **wait time**, which is where scheduling matters.
- **Nearest Car** gives the best average total time in all three profiles because it uses position, direction, and committed route.
- **Zone-based** sits between the other two. It sends trips to the same floor range to the same car, but it ignores how far that car currently is. In down-peak traffic every trip to the lobby belongs to E1's zone, so E1 saturates and the fallback carries the load; even so it has the lowest worst-case total time there, a fairness-versus-efficiency trade-off.
- **Round Robin** spreads load evenly but ignores position, so it has the longest waits.

## Assumptions, Simplifications, and Trade-offs

Full list with rationale: `doc/requirements_analysis.md` §8 (AMB-01 … AMB-32).

- **Delayed assignment when cars are full (deviation from the PDF).** The PDF says the system *immediately* assigns a passenger. Here a seat is reserved at assignment, so if every car is fully reserved the passenger waits in a shared FIFO queue and is assigned as soon as any car has room. This guarantees a car never arrives at a pickup floor without room. Requests are never rejected for lack of capacity.
- **Conservative capacity reservation.** A reserved seat is held from assignment until the passenger alights, even while the passenger is still far away, so a car can count as "full" while physically empty. Example (capacity 2): A and B (10→12) are assigned at T=0; C (1→5) must wait and finishes at T=27 instead of T=4. Accepted for simplicity and correctness.
- **Capacity freed in a tick is assignable from the next tick**, because assignment runs before unloading.
- **Direction rules.** A car boards only passengers travelling in its current direction and finishes its tasks in that direction before reversing. Opposite-direction passengers are picked up after the turnaround. Boarding and alighting take no time.
- **Strict FIFO assignment.** Eligibility depends only on capacity, so FIFO never blocks a passenger who could otherwise be assigned.
- **Starting state.** All cars start at floor 1, idle. Idle cars stay where they are (no parking/repositioning).
- **All three Bonus algorithms are implemented** on one shared engine and routing, so comparisons isolate the assignment policy.
- **Nearest Car cost is an estimate** of the sweep distance using the car's known stops; future assignments can change the real route.
- **Zone-based uses the destination floor** and automatic even partitioning, fixed for the run.
- **Input validation.** Invalid rows (wrong column count, non-integers, negative time, floor out of range, `source == dest`, duplicate ID, out-of-order time, time above `--max-ticks`) are rejected individually and reported; the rest still run. The input must be ordered by time; it is not re-sorted. An empty file or wrong header is a startup error.
- **Max-tick safety limit (default 10,000).** The simulation stops with an error if it is still running at that time. Under correct behavior this is never reached; it turns a potential bug into a clear error. Requests later than the limit are rejected; raise `--max-ticks` for longer inputs.
- **Floors** are consecutive integers 1..N; no basements or skipped floors. One input row is one passenger.

## What I Would Improve With More Time

- Interval-based capacity reservation: reserve a seat only for the part of the route the passenger actually rides, removing the "physically empty but full" effect.
- Zone key on the non-lobby end of a trip (fixes down-peak concentration on E1), or configurable zones.
- Cost functions that optimize the system-wide total time (including the delay a new passenger adds to passengers already assigned), and fairness controls such as a maximum-wait bound.
- Express elevators that skip floors, and idle-car repositioning (e.g., return to the lobby before the morning peak).
- Visualization of the position log (animated building view) for the presentation.

## Time Spent

About one day.

## Project Structure

```text
src/elevator_sim/        simulator package (python -m elevator_sim)
  cli.py                 command-line entry point
  config.py              validated configuration
  request_loader.py      CSV parsing and row validation
  simulation.py          tick loop, FIFO queue, termination, safety limit
  elevator.py            capacity, direction rules, boarding, movement
  strategies/            round_robin.py, nearest_car.py, zone_based.py
  metrics.py, output.py  statistics, CSV files, terminal report
tests/                   pytest suite
e2e/                     end-to-end test runner and independent output checker
scripts/                 request generator and algorithm comparison
pyproject.toml           package metadata (pip install -e .)
data/                    PDF sample and generated traffic
doc/                     requirements analysis, system design, test report,
                         presentation slides (.pptx) and the assignment PDF
```
