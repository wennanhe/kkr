# Elevator System Simulation — System Design

| Item | Value |
|---|---|
| Project | KKR Software Engineering Take-home — Elevator System Simulation |
| Phase | 2 — System Design |
| Input | `doc/requirements_analysis.md` (Final, AMB-01 … AMB-30) |
| Target runtime | CPython 3.10, standard library only (tests use `pytest`) |
| Status | **Final** — reviewed; ready for implementation |
| Last updated | 2026-12-15 |

This document turns the frozen requirements baseline into a concrete, deterministic design. References such as `AMB-25` or `§2.4` point to `requirements_analysis.md`. Design decisions made in this document are numbered `D-xx`.

---

## 1. Design Principles

1. **One engine, pluggable strategies.** All three scheduling algorithms share the same simulation engine, passenger lifecycle, capacity rules, routing, and termination logic. A strategy only answers one question: *which eligible elevator gets this passenger?*
2. **Strategies cannot break the rules.** The engine filters eligible elevators (capacity only, AMB-24) before calling the strategy, so a strategy can never assign to a full elevator.
3. **Routing is independent of the strategy.** How an elevator moves (direction update, stops, boarding) is identical for every algorithm. This makes algorithm comparisons fair.
4. **Fully deterministic.** No randomness, no wall-clock time, no unordered iteration. Every ordering (queue, boarding, ties) is defined.
5. **Standard library only.** `argparse`, `csv`, `dataclasses`, `enum`, `collections.deque`. Easy to run for a reviewer.

---

## 2. Architecture Overview

### 2.1 Package Layout

```text
kkr/
├── src/
│   └── elevator_sim/
│       ├── __init__.py
│       ├── __main__.py          # Entry point: python -m elevator_sim
│       ├── cli.py               # argparse definition, builds SimulationConfig
│       ├── config.py            # SimulationConfig dataclass + validation
│       ├── models.py            # Direction, PassengerState, Passenger
│       ├── elevator.py          # Elevator: state, capacity, direction update, load/unload, move
│       ├── request_loader.py    # CSV parsing and per-row validation
│       ├── simulation.py        # Simulation engine: tick loop, waiting queue, termination
│       ├── strategies/
│       │   ├── __init__.py      # create_strategy(name, config) factory
│       │   ├── base.py          # SchedulingStrategy abstract base class
│       │   ├── round_robin.py
│       │   ├── nearest_car.py   # also exposes estimate_pickup_cost() for reuse
│       │   └── zone_based.py
│       ├── metrics.py           # min/max/avg statistics, observations
│       ├── output.py            # CSV writers, terminal report
│       └── errors.py            # ConfigError, InputFileError, SimulationGuardError
├── tests/
│   ├── test_config.py
│   ├── test_request_loader.py
│   ├── test_elevator.py
│   ├── test_strategies.py
│   ├── test_simulation_scenarios.py
│   ├── test_invariants.py
│   └── test_cli.py
├── scripts/
│   ├── generate_requests.py # reproducible traffic generator (up_peak / down_peak / mixed)
│   └── compare_algorithms.py# runs all three algorithms on one input, prints a table
├── data/
│   ├── sample_requests.csv  # PDF sample input (requires floors >= 51)
│   └── up_peak.csv, down_peak.csv, mixed.csv  # generated, seed 7
├── doc/
├── output/                  # generated; git-ignored
├── e2e/                     # end-to-end runner + independent output checker
├── pyproject.toml           # src layout; pip install -e . ; console script elevator-sim
├── requirements-dev.txt     # pytest (runtime has no dependencies)
├── pytest.ini
├── .gitignore               # .venv/, .idea/, output/, __pycache__/
└── README.md
```

### 2.2 Component Responsibilities and Dependencies

```text
__main__ ──► cli ──► config (validate)
   │
   ├──► request_loader ──► models
   │
   ├──► strategies.create_strategy(...)
   │
   └──► simulation ──► elevator ──► models
             │
             ├──► strategy.select(...)
             ├──► output (position log, streamed)
             └──► metrics ──► output (stats CSV, rejected CSV, terminal)
```

| Component | Owns | Does not do |
|---|---|---|
| `config` | Validated, immutable run configuration | Read request rows |
| `request_loader` | Parsing, row validation, rejected-row records | Scheduling, time |
| `simulation` | Clock, pending list, waiting queue, tick order, termination, guard | Pick elevators; decide movement |
| `elevator` | Its floor, direction, onboard and assigned passengers, direction update, boarding, alighting, moving | Choose which passengers it gets |
| `strategies` | Choosing one elevator among eligible ones | Capacity checks, routing |
| `metrics` / `output` | Statistics and files | Simulation state changes |

---

## 3. Startup Configuration and CLI

**D-01: Configuration is provided by command-line arguments** (`argparse`). Rationale: comparing the three algorithms only requires changing one flag, and runs are easy to script and reproduce in the README.

```text
python -m elevator_sim \
    --input data/sample_requests.csv \
    --elevators 3 \
    --floors 60 \
    --capacity 8 \
    --algorithm NEAREST_CAR \
    [--output-dir output] \
    [--max-ticks 10000]
```

| Argument | Required | Type / values | Validation (§5.1) |
|---|---|---|---|
| `--input` | yes | path | Readable; header exactly `time,id,source,dest`; at least one data row |
| `--elevators` | yes | int | ≥ 1 (no upper bound, AMB-29) |
| `--floors` | yes | int | ≥ 2 (AMB-27) |
| `--capacity` | yes | int | ≥ 1 |
| `--algorithm` | yes | `ROUND_ROBIN`, `NEAREST_CAR`, `ZONE_BASED` (case-insensitive, normalized to upper case) | Must be one of the three |
| `--output-dir` | no | path, default `output` | Created if missing; existing output files are overwritten |
| `--max-ticks` | no | int, default `10_000` | ≥ 1; absolute limit on simulation time, safety guard only (AMB-28, §6.4). Rows with `time > max_ticks` are rejected (§5.2) |

`SimulationConfig` is a frozen dataclass holding these values. All validation happens before the simulation object is created. Any failure raises `ConfigError` or `InputFileError`, which `__main__` turns into a clear message on stderr and a non-zero exit code (§10).

The startup configuration is printed to the terminal before the run (§7.1 of requirements).

---

## 4. Data Model

### 4.1 Enumerations

```python
class Direction(IntEnum):
    DOWN = -1
    IDLE = 0
    UP = 1

class PassengerState(Enum):
    PENDING = auto()    # accepted, request time not reached
    WAITING = auto()    # ingested, in shared FIFO queue, not assigned
    ASSIGNED = auto()   # bound to an elevator, waiting at origin
    ONBOARD = auto()
    COMPLETED = auto()
```

`REJECTED` rows never become `Passenger` objects; they are `RejectedRow` records (§5).

### 4.2 Passenger

```python
@dataclass
class Passenger:
    id: str
    request_time: int
    source: int
    dest: int
    input_line: int                 # 1-based line number in the CSV, for ordering and reporting
    state: PassengerState = PassengerState.PENDING
    elevator_id: int | None = None
    assign_time: int | None = None
    pickup_time: int | None = None
    dropoff_time: int | None = None

    @property
    def direction(self) -> Direction:   # never IDLE, since source != dest
        return Direction.UP if self.dest > self.source else Direction.DOWN
```

Derived metrics (`wait_time`, `travel_time`, `total_time`) are computed in `metrics.py` from the timestamps (AMB-03).

### 4.3 Elevator

```python
class Elevator:
    id: int                          # 1..M (AMB-29)
    capacity: int
    floor: int = 1                   # SC-6
    direction: Direction = Direction.IDLE
    assigned: list[Passenger]        # ASSIGNED, not yet boarded, in assignment order
    onboard: list[Passenger]         # in boarding order
    floors_travelled: int = 0        # for observations
    passengers_served: int = 0

    reserved_count = len(assigned)
    onboard_count  = len(onboard)
    def has_capacity(self) -> bool:
        return self.onboard_count + self.reserved_count < self.capacity
```

Capacity transitions (§2.3) follow directly from moving passengers between the two lists:

| Event | List change | Effect |
|---|---|---|
| Assign | append to `assigned` | `reserved += 1` |
| Board | `assigned` → `onboard` | `reserved -= 1`, `onboard += 1` |
| Alight | remove from `onboard` | `onboard -= 1` |

### 4.4 Invariants

Checked by assertions in tests after every tick (`test_invariants.py`):

| ID | Invariant |
|---|---|
| INV-1 | `onboard_count + reserved_count <= capacity` for every elevator. |
| INV-2 | `1 <= floor <= N`. |
| INV-3 | `direction == IDLE` ⇔ `assigned` and `onboard` are both empty (after step 4 of a tick). |
| INV-4 | Every onboard passenger's destination is strictly ahead of the elevator in its current direction (after step 5). Consequence: an elevator never reverses while carrying passengers. |
| INV-5 | Every passenger is in exactly one place: pending list, waiting queue, one elevator's `assigned`, one elevator's `onboard`, or completed list. |
| INV-6 | An elevator moves at most one floor per tick (SC-10). |

---

## 5. Request Loading and Validation

`request_loader.load_requests(path, floors) -> LoadResult(accepted: list[Passenger], rejected: list[RejectedRow])`

The whole file is read and validated before the simulation starts. This does **not** violate the "no peek ahead" rule (FR-10): the scheduler and engine only see a passenger after it has been ingested at its `request_time`. Validation of later rows never influences scheduling decisions.

### 5.1 File-level checks (startup errors, raise `InputFileError`)

1. File cannot be opened or decoded as UTF-8. The file is opened with `encoding="utf-8-sig"` and `newline=""`, so a UTF-8 BOM (common when a CSV is saved by Excel on Windows) and Windows line endings are accepted.
2. File is empty (zero bytes).
3. Header is not exactly `time,id,source,dest` (surrounding whitespace stripped).
4. Header present but no data rows. Fully blank lines are skipped and do not count as data rows.

### 5.2 Row-level checks (reject row, continue)

Rows are checked in file order. The first failing check determines the reason:

| Order | Check | Reason text |
|---|---|---|
| 1 | Exactly 4 columns | `expected 4 columns, got K` |
| 2 | `id` non-empty after strip | `empty passenger id` |
| 3 | `time`, `source`, `dest` parse as integers | `<field> is not an integer` |
| 4 | `time >= 0` | `negative request time` |
| 5 | `time <= max_ticks` | `request time T exceeds max ticks M` |
| 6 | `1 <= source <= N` and `1 <= dest <= N` | `source/dest floor out of range 1..N` |
| 7 | `source != dest` | `source equals destination` |
| 8 | `id` not already accepted | `duplicate passenger id (first seen on line L)` |
| 9 | `time >= max_accepted_time` | `request time T earlier than previous accepted time T0` |

`max_accepted_time` and the set of seen IDs are updated **only** by accepted rows (AMB-27). Consequently, if the first row with a given ID is rejected for another reason (e.g., floor out of range), a later valid row with the same ID is accepted: "first occurrence" means the first *accepted* occurrence. A row rejected for a duplicate ID does not "consume" the ID again; the first accepted occurrence keeps it.

`RejectedRow(line_number, raw_fields, reason)` keeps the original strings so that malformed rows can still be reported.

If every data row is rejected, loading succeeds with an empty `accepted` list and the simulation runs with zero passengers (AMB-28).

---

## 6. Simulation Engine

### 6.1 State

```python
class Simulation:
    config: SimulationConfig
    elevators: list[Elevator]             # index i holds elevator id i+1
    strategy: SchedulingStrategy
    pending: deque[Passenger]             # accepted, in input order
    waiting: deque[Passenger]             # shared FIFO queue (AMB-23)
    completed: list[Passenger]
    time: int = 0
```

### 6.2 Tick Loop

The loop implements the nine steps of §3.1 / AMB-01 exactly:

```python
def run(self) -> SimulationResult:
    while True:
        t = self.time
        # 1. Ingest: requests with request_time == t, in input order
        while self.pending and self.pending[0].request_time == t:
            p = self.pending.popleft()
            p.state = PassengerState.WAITING
            self.waiting.append(p)            # appended after older waiters -> FIFO

        # 2. Assign: strict FIFO, capacity-only eligibility (AMB-23, AMB-24, AMB-30)
        while self.waiting:
            eligible = [e for e in self.elevators if e.has_capacity()]
            if not eligible:
                break                          # nobody behind the head can be assigned either
            p = self.waiting[0]
            e = self.strategy.select(p, eligible, t)
            self.waiting.popleft()
            e.assign(p, t)

        for e in self.elevators:               # elevators processed in ID order
            self.completed += e.unload(t)      # 3. Unload
            e.update_direction()               # 4. Update direction (§7.1)
            e.load(t)                          # 5. Load

        self.position_log.write(t, [e.floor for e in self.elevators])   # 6. Log

        if self._is_finished():                # 7. Check termination (§6.3)
            return self._result(end_time=t)

        if t >= self.config.max_ticks:          # safety guard (AMB-28), see §6.4
            raise SimulationGuardError(...)

        for e in self.elevators:               # 8. Move
            e.move()
        self.time += 1                         # 9. Advance time
```

Why the assignment loop may stop at the first failure: eligibility depends only on capacity, which is the same for every passenger. If the queue head cannot be assigned, nobody behind it can be, so stopping preserves strict FIFO with no head-of-line blocking (AMB-24).

Steps 3–5 for one elevator do not affect any other elevator, so processing elevators one by one in ID order is equivalent to processing each step for all elevators.

### 6.3 Termination

```python
def _is_finished(self) -> bool:
    return (not self.pending
            and not self.waiting
            and all(not e.assigned and not e.onboard for e in self.elevators))
```

All rows have already been examined by the loader, so condition 1 of §6 is always met at run time. Because the check runs after logging, the last row of the position log is the tick of the final drop-off (AMB-28). With zero accepted passengers the loop finishes at `t = 0` with a single log row.

### 6.4 Maximum-Tick Guard

**D-11: The guard is an absolute limit on simulation time, default `max_ticks = 10_000`.** It is a simple, easily explained bound rather than one derived from the input.

- If `t` reaches `max_ticks` without termination, `SimulationGuardError` is raised with the current tick and the number of unfinished passengers (exit code 3).
- Requests whose time is greater than `max_ticks` can never be completed, so the loader rejects them individually (§5.2, check 5) instead of letting one row abort the whole run.
- A request with time close to `max_ticks` may still not finish before the limit; in that case the guard fires. This is an accepted limitation of a fixed bound and is explained in the README; `--max-ticks` can be raised for larger inputs.
- Under correct behavior and realistic inputs the guard is never reached; it exists to turn an implementation bug (starvation, oscillation) into a clear error instead of an endless run. Tests use a small `max_ticks` to verify that it fires.
---

## 7. Elevator Routing

Routing is the same for every strategy. It is a LOOK-style sweep driven entirely by the direction update rules (§2.4, AMB-25). There is no separate "target floor" state: the direction plus the task set fully determine movement.

### 7.1 Tasks and Direction Update (tick step 4)

The **tasks** of an elevator are:

- the destination floor of every onboard passenger, and
- the pickup floor (`source`) of every assigned passenger.

Destination floors of assigned-but-not-boarded passengers are not tasks yet; they become tasks when the passenger boards.

```python
def update_direction(self) -> None:
    if not self.onboard and not self.assigned:
        self.direction = Direction.IDLE                       # rule 3
        return

    if self.direction == Direction.IDLE:                     # rule 4: leaving IDLE
        here = [p for p in self.assigned if p.source == self.floor]
        if here:
            self.direction = here[0].direction                # earliest assigned at this floor
        else:
            first = self.assigned[0]                          # earliest assigned overall
            self.direction = Direction.UP if first.source > self.floor else Direction.DOWN
        return

    d = self.direction
    if self._has_task_ahead(d) or self._waiting_here(d):     # rule 1: keep
        return
    self.direction = Direction(-d)                            # rule 2: reverse
```

- `_has_task_ahead(d)`: some task floor is strictly beyond `self.floor` in direction `d`.
- `_waiting_here(d)`: some assigned passenger at `self.floor` wants direction `d`.

**Completeness of rule 2.** When rules 1 and 3 do not apply, the elevator still has at least one task, and none is ahead in `d` and no passenger here wants `d`. INV-4 means no onboard destination can be behind, so the remaining tasks are either pickups behind or passengers here who want `-d`. Reversing is therefore always correct. In the implementation, an assertion checks that a task exists in `-d` or a passenger here wants `-d`.

Rule 1 includes `_waiting_here(d)` (AMB-31): an elevator whose last remaining task is a same-direction passenger at the current floor **keeps** its direction, so that passenger boards in the same tick. Without this, the elevator would reverse, the passenger could not board, and the elevator could flip direction at that floor.

### 7.2 Unload, Load, Move

```python
def unload(self, t) -> list[Passenger]:
    out = [p for p in self.onboard if p.dest == self.floor]
    for p in out:
        self.onboard.remove(p); p.dropoff_time = t; p.state = COMPLETED
    self.passengers_served += len(out)
    return out

def load(self, t) -> None:
    if self.direction == Direction.IDLE:
        return
    board = [p for p in self.assigned
             if p.source == self.floor and p.direction == self.direction]
    for p in board:                    # in assignment order
        self.assigned.remove(p); self.onboard.append(p)
        p.pickup_time = t; p.state = ONBOARD

def move(self) -> None:
    if self.direction != Direction.IDLE:
        self.floor += int(self.direction)
        self.floors_travelled += 1
```

Boarding never fails for capacity: each boarding passenger already holds a reservation, and boarding converts reserved to onboard one-for-one (INV-1).

### 7.3 Worked Examples (become scenario tests)

**Turnaround (§2.4 example).** One elevator idle at floor 1; at T=0 a passenger requests 5→1.

| T | Floor | Step 4 direction | Event |
|---|---|---|---|
| 0 | 1 | IDLE → UP (pickup 5 is above) | assigned |
| 1–3 | 2–4 | UP (task ahead) | — |
| 4 | 5 | UP → DOWN (nothing ahead; passenger here wants DOWN) | boards, wait 4 |
| 8 | 1 | DOWN | alights, travel 4, total 8 |

**Capacity reservation (§2.3 example).** Capacity 2; at T=0 A 10→12, B 10→12, C 1→5. A and B are assigned; C queues. A and B board at T=9 and alight at T=11, where the elevator becomes IDLE. C is assigned at T=12, the elevator turns DOWN, C boards at T=23 (rule 2 reversal at floor 1) and alights at T=27.

### 7.4 Eventual Service (BO-1)

1. **Onboard passengers** are delivered within the current sweep: their destinations are always ahead (INV-4), and the elevator keeps its direction while any task is ahead, so it reaches every destination in at most N−1 moves.
2. **Assigned passengers** are reached within at most two reversals: the elevator only reverses at the end of its tasks in one direction, and a LOOK sweep passes every pickup floor in both directions. Because boarding cannot fail for capacity, the passenger boards the first time the elevator is at the pickup floor moving in the passenger's direction.
3. **Waiting passengers.** Every assigned passenger is delivered in bounded time (points 1 and 2), so reservations are released in bounded time. The FIFO queue head therefore obtains capacity in bounded time, and no newer passenger can overtake it (AMB-23).

So every accepted passenger is completed. The max-tick guard exists only to catch implementation bugs that would break this argument.

---

## 8. Scheduling Strategies

### 8.1 Interface

```python
class SchedulingStrategy(ABC):
    name: str

    @abstractmethod
    def select(self, passenger: Passenger, eligible: list[Elevator], now: int) -> Elevator:
        """Return one elevator from `eligible` (non-empty, sorted by elevator id).
        Must be deterministic. Must not mutate any state other than the strategy's own."""
```

`create_strategy(name, config)` maps `ROUND_ROBIN`, `NEAREST_CAR`, and `ZONE_BASED` to their classes. All strategies break ties by the smaller elevator ID (AMB-17). Because `eligible` is sorted by ID, `min(eligible, key=lambda e: (cost(e), e.id))` achieves this.

### 8.2 Round Robin

**D-02: The pointer advances only on a successful assignment, to the elevator after the chosen one.**

```python
pointer = 0          # index of the next elevator to try (elevator id = index + 1)

def select(p, eligible, now):
    ids = {e.id for e in eligible}
    for k in range(M):
        idx = (pointer + k) % M
        if idx + 1 in ids:
            pointer = (idx + 1) % M
            return next(e for e in eligible if e.id == idx + 1)
```

Ineligible (full or fully reserved) elevators are skipped without consuming a turn. The strategy ignores position and direction; it is the baseline for comparison.

### 8.3 Nearest Car

**D-03: The cost is the estimated number of ticks until the elevator can board the passenger, following its current LOOK sweep.** Because boarding and alighting take no time, the estimate is pure floor distance along the sweep path.

Notation: elevator at floor `f`, direction `d`; passenger at `s`, direction `pd`. Let `S` be the elevator's known stop floors: `{f}` ∪ onboard destinations ∪ assigned pickups ∪ assigned destinations. Let `hi = max(S)` and `lo = min(S)`.

| Elevator | Passenger | Cost |
|---|---|---|
| `IDLE`, no assigned passengers | any | `abs(s - f)` |
| `IDLE`, but already assigned passengers this tick | any | treated as moving in the direction it will take (rule 4 of §7.1), then the rows below apply |
| `UP` | `pd = UP` and `s >= f` (on the way) | `s - f` |
| `UP` | `pd = DOWN` | `top = max(hi, s)`; `(top - f) + (top - s)` |
| `UP` | `pd = UP` and `s < f` (behind) | `bottom = min(lo, s)`; `(hi - f) + (hi - bottom) + (s - bottom)` |
| `DOWN` | mirror image of the three `UP` rows | |

Choose `min(eligible, key=(cost, id))`.

This is an estimate, not an exact prediction. Using all known stops for `hi`/`lo` can slightly overestimate a sweep, and future assignments can extend it. This is accepted: the estimate is deterministic, cheap (O(passengers of that elevator)), and captures position, direction, and committed route as required by §4.3. `estimate_pickup_cost()` is a pure function so Zone-based can reuse it and tests can check it directly.

### 8.4 Zone-based

**D-04: Automatic even partitioning, one zone per elevator.** Floors `1..N` are split into `M` contiguous bands. With `base = N // M` and `r = N % M`, the first `r` elevators get `base + 1` floors and the rest get `base`. Elevator 1 serves the lowest band. If `M > N`, elevators beyond the N-th get an empty zone and act only as fallback.

Example: N=60, M=3 → E1: 1–20, E2: 21–40, E3: 41–60. N=10, M=3 → E1: 1–4, E2: 5–7, E3: 8–10.

**D-05: The zone key is the passenger's destination floor** (AMB-32). In a destination-dispatch system the destination is known at request time, and in up-peak traffic from the lobby this spreads passengers across elevators by the floors they are going to.

**D-06: Fallback.** If the home elevator is eligible, choose it. Otherwise choose among the eligible elevators using the Nearest Car cost (tie: smaller ID). Since eligibility is capacity-only and the engine never calls the strategy with an empty list, a passenger is never left waiting just because its zone elevator is busy.

**Known weakness (for README and presentation).** With a destination-floor key, all trips down to the lobby (destination floor 1) map to E1. In down-peak traffic E1 fills up first, and the remaining requests fall back to Nearest Car behavior. This is a useful observation when comparing algorithms, not a defect.

---

## 9. Metrics and Output

### 9.1 Output Files

All files are written to `--output-dir` (default `output/`), UTF-8, with a header row.

| File | Columns | Notes |
|---|---|---|
| `elevator_positions.csv` | `time,E1,E2,…,EM` | One row per tick from `T=0` through the end tick, written incrementally during the run (no large in-memory log). |
| `passenger_stats.csv` | `passenger_id,request_time,pickup_time,dropoff_time,wait_time,travel_time,total_time,elevator_id` | Completed passengers in input order. `elevator_id` is an extra column, useful for analysis. |
| `rejected_requests.csv` | `line_number,time,id,source,dest,reason` | Original strings. Missing fields are left empty; extra columns are reported in `reason`. Always written, possibly with only the header. |

### 9.2 Statistics

`metrics.summarize(completed)` returns min, max, and average for wait, travel, and total time (AMB-21). Averages are shown with two decimals. With zero completed passengers every value is `N/A` (no division by zero).

### 9.3 Terminal Report

```text
=== Configuration ===
Algorithm: NEAREST_CAR | Elevators: 3 | Floors: 60 | Capacity: 8
Input: data/sample_requests.csv

=== Requests ===
Rows read: 103 | Accepted: 100 | Rejected: 3 (see output/rejected_requests.csv)
  line 7: source/dest floor out of range 1..60
  ...   (first 5 shown)

=== Results ===
Simulation ended at T=412 | Completed passengers: 100
              min     max     avg
Wait time       0      57   14.32
Travel time     1      50   21.07
Total time      3      88   35.39

=== Observations ===
Elevator  Served  Floors travelled
E1            41               380
E2            33               355
E3            26               298
Longest wait: passenger42 (57 ticks) | Longest total: passenger77 (88 ticks)
Peak waiting-queue length: 12 at T=5

Output files: output/elevator_positions.csv, output/passenger_stats.csv, output/rejected_requests.csv
```

The observations section satisfies FR-13: load balance between elevators, the worst-served passengers, and queue pressure caused by capacity reservation. The engine tracks the peak waiting-queue length during the run.

---

## 10. Error Handling and Exit Codes

| Situation | Behavior | Exit code |
|---|---|---|
| Success | Report and files written | `0` |
| Invalid configuration value, unreadable/empty input, wrong header | `Error: <message>` on stderr; simulation not started; no output files | `1` |
| Missing or unknown CLI argument | argparse usage message | `2` (argparse default) |
| Max-tick guard triggered | `Error: simulation exceeded max ticks (...)` on stderr; files written so far are kept for debugging | `3` |

Invalid rows are never errors; they only appear in the rejected report.

---

## 11. Determinism

| Source of ordering | Rule |
|---|---|
| Ingestion | Input file order (ties in `time` keep file order) |
| Waiting queue | FIFO; new arrivals appended after existing waiters |
| Eligible list given to strategies | Sorted by elevator ID |
| Strategy ties | Smaller elevator ID |
| Per-tick elevator processing | Elevator ID order |
| Boarding at a floor | Assignment order |
| Unloading at a floor | Boarding order (order does not affect results) |
| Data structures | `list` / `deque` only for anything iterated; no iteration over `set` or `dict` where order matters |

Running the same input and configuration twice produces byte-identical output files.

---

## 12. Testing Plan

Framework: `pytest`. Scenario tests build a `Simulation` in memory from a list of rows, without files.

### 12.1 Unit Tests

| Area | Cases |
|---|---|
| `config` | Each invalid value (elevators 0, floors 1, capacity 0, unknown algorithm); case-insensitive algorithm name |
| `request_loader` | Every row check in §5.2; first failing check wins; out-of-order baseline not moved by rejected rows; duplicate ID keeps the first; empty file / header-only / wrong header raise `InputFileError`; all rows rejected → empty accepted list |
| `elevator` | Each direction rule (keep, reverse, IDLE, leaving IDLE); last task is a same-direction passenger here (keep); load respects direction; capacity transitions |
| `nearest_car` | Cost for each table row in §8.3, both directions; tie goes to smaller ID |
| `round_robin` | Cyclic order; skipping full elevators; pointer after chosen elevator |
| `zone_based` | Partitions for N=60/M=3, N=10/M=3, M>N; home elevator chosen by destination floor; fallback when home is full |

### 12.2 Scenario Tests (expected timelines)

| ID | Scenario | Expected |
|---|---|---|
| SCN-1 | Same-tick pickup: idle elevator at 1, request at T=0, 1→10 | pickup 0, dropoff 9, wait 0 |
| SCN-2 | Turnaround (§7.3) | pickup 4, dropoff 8 |
| SCN-3 | Capacity reservation A/B/C (§7.3) | C assigned 12, pickup 23, dropoff 27 |
| SCN-4 | FIFO: three requests at the same tick, capacity 1 | Assigned in input order |
| SCN-5 | Freed capacity is assignable only next tick (AMB-30) | Queued passenger assigned at T+1 |
| SCN-6 | Opposite-direction passenger at an intermediate floor | Elevator passes, finishes sweep, returns |
| SCN-7 | Intermediate same-direction pickup | Boards on the way, no extra ticks |
| SCN-8 | Requests arriving after an idle gap | Log has a row for every tick in the gap |
| SCN-9 | Termination | Last position-log row time == max dropoff time |
| SCN-10 | Zero accepted passengers | Log has only `T=0`; stats N/A |
| SCN-11 | Max-tick guard with `max_ticks` set very small | `SimulationGuardError` |
| SCN-13 | Request with `time > max_ticks` among valid rows | That row rejected (`exceeds max ticks`); the others complete normally |
| SCN-12 | PDF sample input, N=60, each algorithm | All complete; outputs are deterministic across two runs |

### 12.3 Invariant / Stress Tests

For each algorithm, generate random request sets from fixed seeds (various M, N, capacity, bursty arrivals). After every tick assert INV-1 … INV-6, and at the end assert that every accepted passenger is `COMPLETED` with `wait + travel == total`.

---

## 13. Requirements Traceability

| Requirement | Design |
|---|---|
| AMB-01 tick order | §6.2 |
| AMB-03 time definitions | §4.2, §9.2 |
| AMB-04 same-tick pickup | §7.1 rule 4 + §6.2 order; SCN-1 |
| AMB-05 / FR-11 position log | §6.2 step 6, §9.1 |
| AMB-06 / FR-8 locked assignment | `Elevator.assign`; no reassignment API exists |
| AMB-08 / AMB-26 capacity reservation | §4.3, §7.2 |
| AMB-09 / AMB-19 / AMB-25 direction and stops | §7.1, §7.2 |
| AMB-14 / AMB-27 input validation | §5 |
| AMB-16 / AMB-28 termination, guard, empty input | §6.3, §6.4, §5.1 |
| AMB-17 tie-breaking | §8.1, §11 |
| AMB-20 / AMB-21 outputs and statistics | §9 |
| AMB-23 FIFO queue | §6.2 step 2 |
| AMB-24 capacity-only eligibility | §6.2 step 2, §8.1 |
| AMB-29 elevator IDs | §4.3, §9.1 |
| AMB-31 direction rule gap | §7.1 rule 1 |
| AMB-32 zone partitioning and key | §8.4 |
| AMB-30 assignment capacity timing | §6.2 order; SCN-5 |
| FR-4 three algorithms | §8 |
| BO-1 no starvation | §7.4, §12.3 |

---

## 14. Design Decisions Summary

| ID | Decision |
|---|---|
| D-01 | Configuration via command-line arguments (argparse). |
| D-02 | Round Robin pointer advances only on successful assignment, to the elevator after the chosen one. |
| D-03 | Nearest Car cost = estimated ticks until boarding along the current LOOK sweep (§8.3 table). |
| D-04 | Zone-based uses automatic even partitioning, one contiguous zone per elevator. |
| D-05 | Zone key is the passenger's destination floor. |
| D-06 | Zone fallback: Nearest Car cost among eligible elevators. |
| D-07 | Routing is LOOK-style and strategy-independent, driven only by the direction update rules (§7.1). |
| D-08 | The whole input file is validated up front; scheduling only sees ingested passengers. |
| D-09 | Output files: `elevator_positions.csv`, `passenger_stats.csv`, `rejected_requests.csv` in `--output-dir` (default `output/`). |
| D-10 | Exit codes 0 / 1 / 2 / 3 as in §10. |
| D-11 | Max-tick guard is an absolute limit, default 10,000; rows with `time > max_ticks` are rejected at load. |

---

## 15. README Notes and Future Improvements

**Assumptions and trade-offs to document in the README:**

- Delayed assignment when capacity is unavailable, a deviation from "immediately assigns" (AMB-23).
- Conservative capacity reservation and its cost, with the A/B/C example (AMB-26).
- Capacity freed in a tick is assignable from the next tick (AMB-30).
- All three Bonus algorithms are implemented (FR-4); routing is shared, so comparisons isolate the assignment policy.
- Nearest Car cost is an estimate (§8.3).
- Zone-based destination-floor key and its down-to-lobby weakness (§8.4).

**Known limitation:** simulation time is capped by `--max-ticks` (default 10,000, D-11). Rows with a request time above the cap are rejected, and a run that is still busy at the cap stops with an error. The cap can be raised on the command line; it also bounds the size of the position log, since every tick is logged.

**Future improvements:**

- Interval-based (ride-overlap) capacity reservation.
- Zone key based on the non-lobby end of the trip (fixes the down-peak concentration), or configurable zone boundaries.
- A `--algorithm ALL` mode that runs all three algorithms on the same input and prints a comparison table.
- Express elevators and idle-elevator parking (out of scope, §10 of requirements).
- Visualization of the position log for the presentation.
