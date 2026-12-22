# `elevator_sim` — the simulator package

This folder is the whole simulator: a discrete-time simulation of a destination-dispatch elevator system. It is run with `python -m elevator_sim ...` (or `elevator-sim ...` after `pip install -e .`). It uses only the Python standard library.

## How the pieces fit together

```text
__main__.py ─► cli.py ─► config.py            (validate the startup configuration)
                  ├────► request_loader.py    (read and validate the request CSV)
                  ├────► simulation.py ─► elevator.py         (tick loop, car behavior)
                  │            └────────► strategies/         (which car gets a passenger)
                  └────► output.py ─► metrics.py              (CSV files, terminal report)
```

One simulation engine is shared by all three scheduling algorithms. The engine decides *when* things happen (the tick order) and which cars are *eligible* (capacity only). A strategy only decides *which* eligible car gets a passenger. The cars' routing (direction rules, boarding, movement) is the same for every algorithm, so algorithm comparisons are fair.

## Files

| File | Purpose |
|---|---|
| `__init__.py` | Marks the folder as a Python package and holds the version number. |
| `__main__.py` | Entry point for `python -m elevator_sim`. It only calls `cli.main()` and exits with its return code. |
| `cli.py` | Command-line interface. Defines the arguments (`--input`, `--elevators`, `--floors`, `--capacity`, `--algorithm`, `--output-dir`, `--max-ticks`), builds the configuration, loads the requests, runs the simulation, writes the output files, and prints the report. Maps failures to exit codes: 0 success, 1 startup error, 2 usage error, 3 max-tick guard. |
| `config.py` | `SimulationConfig`: the immutable, validated run configuration. Rejects invalid values at startup (elevators ≥ 1, floors ≥ 2, capacity ≥ 1, max ticks ≥ 1, known algorithm name) and normalizes the algorithm name to upper case. Also defines the defaults (max ticks 10,000, output folder `output`). |
| `models.py` | Core data types: `Direction` (UP / DOWN / IDLE), `PassengerState` (PENDING → WAITING → ASSIGNED → ONBOARD → COMPLETED), `Passenger` (request data, timestamps, and the derived wait, travel and total times), and `RejectedRow` (an invalid input row with its reason). |
| `request_loader.py` | Reads the request CSV and validates it. File-level problems (missing or empty file, wrong header, no data rows) raise an error and stop the program. Row-level problems (wrong column count, non-integers, negative time, time above max ticks, floor out of range, `source == dest`, duplicate ID, out-of-order time) reject only that row with a reason. Tolerates a UTF-8 BOM, Windows line endings, and blank lines. |
| `simulation.py` | The engine. Owns the clock, the pending requests, and the shared FIFO waiting queue. Runs each tick in the fixed order: ingest → assign → unload → update direction → load → log positions → check termination → move → advance time. Stops when every accepted passenger is delivered, or raises an error if the max-tick guard is reached. |
| `elevator.py` | One elevator car. Tracks its floor, direction, assigned passengers (seats reserved) and onboard passengers. Implements assignment with capacity reservation, unloading, the direction update rules (keep, reverse, become idle, leave idle), boarding of same-direction passengers, and moving one floor per tick. |
| `errors.py` | The program's error types: `ConfigError` (bad configuration), `InputFileError` (unusable request file), `SimulationGuardError` (max-tick limit reached). |
| `metrics.py` | Computes minimum, maximum and average wait, travel and total time over completed passengers. Returns N/A values when nobody completed, so there is no division by zero. |
| `output.py` | Writes the three CSV files (`elevator_positions.csv`, streamed one row per tick; `passenger_stats.csv`; `rejected_requests.csv`) and formats the terminal report (configuration, request counts, statistics, per-car observations). |
| `strategies/` | The three scheduling algorithms. See [`strategies/README.md`](strategies/README.md). |

Design details for every module: [`doc/system_design.md`](../../doc/system_design.md).
