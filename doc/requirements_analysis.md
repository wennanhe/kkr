# Elevator System Simulation — Requirements Analysis

| Item | Value |
|---|---|
| Project | KKR Software Engineering Take-home — Elevator System Simulation |
| Phase | 1 — Requirements Discovery |
| Source of Truth | `doc/Take_home_Elevator.pdf` (3 pages) |
| Status | **Final** — requirements baseline frozen after clarification review. Remaining items in §9 are System Design details, not open requirement questions. |
| Last updated | 2026-12-15 |

## 0. Conventions

### Requirement status tags

| Tag | Meaning |
|---|---|
| **[Explicit]** | Stated directly in the assignment PDF. |
| **[Confirmed]** | Agreed during requirements clarification; not necessarily stated in the PDF. |
| **[Needs Design]** | The high-level behavior is agreed, but a deterministic implementation detail remains to be designed. |
| **[Technical Assumption]** | An implementation assumption that must be documented in the README. |
| **[Optional Recommendation]** | A suggestion beyond the assignment; not part of the committed scope. |

Page references (P1–P3) refer to the assignment PDF page numbers.

---

## 1. Project Overview and Objectives

The project is a Python-based, discrete-time simulation of a destination-dispatch elevator system. Each passenger request specifies both an origin and a destination. The system assigns the passenger to a particular elevator, and the passenger remains assigned to that elevator.

The implementation must support three selectable scheduling algorithms: Round Robin, Nearest Car, and Zone-based. The scheduling algorithm is selected during the program's startup configuration and remains active for the entire simulation run.

### 1.1 Business Objectives

| ID | Requirement | Source | Status / Notes |
|---|---|---|---|
| BO-1 | Serve every accepted passenger request eventually; no passenger may be starved indefinitely. | P1, Objectives #1 | [Explicit] |
| BO-2 | Minimize passenger total time, where `total_time = wait_time + travel_time`. | P1, Objectives #2 | [Explicit] The primary comparison/optimization metric is average passenger total time. |
| BO-3 | Respect elevator constraints, including capacity and direction logic. | P1, Objectives #3 | [Explicit] The detailed capacity and direction rules are defined in the confirmed decisions below. |

### 1.2 Functional Requirements

| ID | Requirement | Source | Status / Notes |
|---|---|---|---|
| FR-1 | Configure the number of elevators. The assignment gives 1–10 as an example range. | P1, Requirements | [Explicit] [Confirmed] Any positive integer is accepted; no hard upper bound (1–10 in the PDF is only an example). Elevators are identified by IDs `1..M`. |
| FR-2 | Configure the number of floors `N`. | P1, Requirements | [Explicit] Floor numbering is 1 through N. [Confirmed] N must be ≥ 2. |
| FR-3 | Configure the maximum passenger capacity of each elevator. | P1, Requirements | [Explicit] |
| FR-4 | Implement scheduling algorithms that respect the objectives and system constraints. | P2, top; P2, Bonus | [Explicit] for one scheduler. [Confirmed scope expansion] All three algorithms from the optional Bonus section (Round Robin, Nearest Car, Zone-based) are required in this project. |
| FR-5 | Accept passenger requests with fields `time,id,source,dest`. | P2, Input | [Explicit] Each request represents exactly one passenger. |
| FR-6 | A passenger supplies both origin and destination when making a request. | P1, System Type | [Explicit] |
| FR-7 | Assign each accepted passenger to a specific elevator as part of request processing. | P1, System Type | [Confirmed — intentional deviation] The PDF says the system *immediately* assigns each passenger. This design assigns immediately when an elevator can reserve capacity; otherwise the passenger is held in a shared FIFO waiting queue and assigned in a later tick to whichever elevator first has capacity. Rationale: guarantees the assigned elevator always has room at pickup. Must be explained in the README. See §2.2 and AMB-23. |
| FR-8 | A passenger cannot change their destination after submitting the request. | P1, System Type | [Explicit] [Confirmed] The system also locks the elevator assignment once made; it does not automatically reassign that passenger. |
| FR-9 | Advance the simulation one time unit at a time, including periods when no new request arrives. | P1, Time Modeling | [Explicit] |
| FR-10 | Do not use future requests when making a scheduling decision. Only requests whose request time is the current simulation time may be ingested. | P2, Input | [Explicit] |
| FR-11 | Log the position of every elevator at every time step, starting at `T=0`, to a file. | P2, Output #1 | [Explicit] [Confirmed] Position is sampled at the start of each tick, before movement. |
| FR-12 | Report minimum, maximum, and average wait time and total time. | P2, Output #2 | [Explicit] |
| FR-13 | Report useful observations about time distributions or system behavior. | P2, Output #2 | [Explicit] The agreed report includes travel-time statistics, but does not add percentile statistics. |

### 1.3 Startup Configuration Requirements

The program must have an explicit configuration phase before the simulation begins.

At startup, the program must collect or load the configuration values needed to initialize the simulation, including:

1. Number of elevators.
2. Number of floors.
3. Maximum passenger capacity per elevator.
4. Scheduling algorithm: `ROUND_ROBIN`, `NEAREST_CAR`, or `ZONE_BASED`.
5. Passenger request input source, using the agreed request schema.

The selected scheduling algorithm is fixed for the duration of that simulation run. The program must initialize the elevators and the selected scheduling strategy from this configuration before processing requests.

**Configuration validation and failure behavior:**

- Global configuration values must be validated before the simulation starts.
- Invalid global configuration (for example, a non-positive elevator count or capacity, a floor count below 2, an unsupported scheduling algorithm, or an unreadable/empty request file; see §5.1) must cause startup to fail with a clear error message. The simulation must not start.
- Invalid individual passenger requests are handled separately during input validation: reject the invalid request, record the reason, and continue processing other valid requests.
- The exact interaction style for configuration (interactive prompts, command-line arguments, or a configuration file) is a System Design decision; the existence of a startup configuration phase is a confirmed requirement.

### 1.4 Non-Functional Requirements

| ID | Requirement | Source | Status / Notes |
|---|---|---|---|
| NFR-1 | Implement the solution in Python. | P1 Requirements; P3 Deliverables | [Explicit] |
| NFR-2 | Deliver the code in a public GitHub repository. | P3, Deliverables | [Explicit] |
| NFR-3 | Provide a `README.md` explaining how to run the program, time spent, assumptions/simplifications/trade-offs, and future improvements. | P3, Deliverables | [Explicit] |
| NFR-4 | Be prepared to present the simulation and explain design decisions. | P3, Presentation | [Explicit] |
| NFR-5 | Deterministic behavior and automated tests. | Not explicitly required by PDF | [Confirmed project quality expectation] Deterministic tie-breaking is defined below; tests should cover the confirmed rules. |

### 1.5 System Constraints and Shared Rules

| ID | Constraint / Rule | Source | Status / Notes |
|---|---|---|---|
| SC-1 | One time unit (one tick) represents one floor of elevator movement, up or down. | P1, Time Modeling | [Explicit] |
| SC-2 | Simulation time is discrete and is not synchronized to wall-clock time. | P1, Time Modeling | [Explicit] |
| SC-3 | Elevator passenger occupancy must never exceed its configured capacity. | P1, Objectives #3 | [Explicit] Capacity reservations are also counted, as described below. |
| SC-4 | The system is a destination-dispatch system. | P1, System Type | [Explicit] |
| SC-5 | Scheduling decisions are online and must not depend on future requests. | P2, Input | [Explicit] |
| SC-6 | All elevators start at floor 1 and initially have state `IDLE`. | Clarification | [Confirmed] |
| SC-7 | When an elevator becomes idle, it remains at the floor where it completed its last task; it does not automatically return to the lobby or reposition itself. | Clarification | [Confirmed] |
| SC-8 | Floors are numbered consecutively from 1 through N. Basement floors, negative floor numbers, and skipped/special floor numbering are out of scope. | Clarification | [Confirmed] |
| SC-9 | Boarding and alighting are instantaneous and consume no simulation time. | Clarification | [Confirmed] |
| SC-10 | Elevator movement is at most one floor per tick. | P1, Time Modeling | [Explicit] |

---

## 2. Passenger, Capacity, and Elevator Behavior

### 2.1 Passenger Request Model

The input schema remains:

```csv
time,id,source,dest
0,passenger1,1,51
0,passenger2,1,37
10,passenger3,20,1
```

| Field | Meaning |
|---|---|
| `time` | Non-negative integer simulation time at which the request is made |
| `id` | Unique passenger identifier |
| `source` | Origin floor, in the range 1 through N |
| `dest` | Destination floor, in the range 1 through N |

Each row represents one passenger and consumes one unit of elevator capacity. Group requests / multiple passengers per input row are not supported in this version.

A valid request must have a unique, non-empty ID, a non-negative request time, valid origin and destination floors, and `source != dest`. Input requests must be ordered by non-decreasing `time`. Requests sharing the same timestamp are processed in their original input order. The program does not sort the input automatically.

### 2.2 Passenger Lifecycle and Assignment

A passenger follows this lifecycle:

`PENDING (not yet arrived) -> WAITING -> ASSIGNED -> ONBOARD -> COMPLETED`

An invalid request is marked `REJECTED` and is not included in the simulation.

If a passenger is assigned in the same tick the request arrives, `WAITING` is only a transient state within that tick; this is expected.

- A request becomes eligible for processing at its specified request time.
- At that tick, the system ingests the request and attempts to assign it to an eligible elevator.
- Once assigned, the passenger's elevator assignment is locked. The system does not automatically reassign the passenger.
- A passenger's destination is immutable after request submission.
- If no elevator can reserve capacity for the passenger at that time, the request is **not rejected**. The passenger enters a shared waiting queue in state `WAITING` (unassigned, not bound to any elevator).
- The shared waiting queue is strictly FIFO: ordered by request time, then by original input order. At every assignment step, queued passengers are considered before newly arrived ones, and in queue order, so a newer request can never take capacity ahead of an older waiting passenger. This prevents starvation of unassigned passengers (BO-1).
- While in the shared waiting queue, the passenger may be assigned to any elevator that obtains capacity first; only after assignment is the elevator binding locked.
- An assigned passenger remains a committed task of that elevator and must eventually be served.

### 2.3 Capacity Reservation

Capacity is reserved at assignment time, not only when the passenger physically boards.

The invariant is:

```text
onboard_count + reserved_count <= max_capacity
```

State transitions:

- On assignment: `reserved_count += 1`.
- On boarding: `reserved_count -= 1` and `onboard_count += 1`.
- On alighting: `onboard_count -= 1`.

A fully occupied or fully reserved elevator cannot receive another assignment. This prevents an assigned passenger from arriving at pickup and finding that the elevator has no capacity because other passengers were assigned earlier.

**Known trade-off (accepted):** reservation-at-assignment is conservative. A reserved passenger occupies capacity from assignment until alighting, even while still waiting far away, so an elevator may be counted as "full" while physically empty, and a passenger whose ride would never overlap with the reserved passengers cannot be assigned.

Example: one elevator, capacity 2, idle at floor 1. At T=0, A (10→12) and B (10→12) are assigned and reserve both units; C (1→5) arrives at the same time and must queue, although C could ride 1→5 before A and B board at floor 10. Timeline: A and B board at floor 10 at T=9 and alight at floor 12 at T=11. Because assignment (tick step 2) runs before unloading (step 3), the capacity freed at T=11 is not assignable until T=12 (see AMB-30). C is assigned at T=12, the elevator travels 12→1 and C boards at T=23, then travels 1→5 and C alights at T=27 (wait time 23, total time 27, instead of a total time of 4).

This simplification is accepted for correctness and simplicity, and must be documented in the README under assumptions/trade-offs. Interval-based (ride-overlap) capacity reservation is listed as a future improvement (§10).

### 2.4 Direction and Intermediate Stops

- An elevator boards only passengers whose travel direction matches the elevator's current direction.
- An elevator does not pick up an opposite-direction passenger while travelling in its current direction.
- An elevator completes its committed tasks in the current direction before reversing.
- Intermediate stops are allowed. While travelling in a direction, an elevator may stop at an intermediate floor to pick up an eligible, already assigned passenger travelling in the same direction, provided capacity is available.
- Passengers whose destinations are reached are unloaded immediately.
- At a floor where both unloading and boarding are possible, unloading happens first, then boarding. Capacity freed by alighting may be used immediately for boarding.
- A passenger travelling in the opposite direction must wait until the elevator is travelling in that passenger's direction.
- Boarding and alighting do not consume time.
- **Stops vs. boarding:** an elevator's stop targets are the pickup floors and destination floors of all passengers assigned to it, regardless of the passengers' travel direction. Boarding at a stop still requires the passenger's direction to match the elevator's (possibly just-updated) direction.

**Direction update rules (tick step 4, instantaneous):**

1. **Keep direction** if there is still a task ahead in the current direction (an onboard passenger's destination ahead, or an assigned pickup floor ahead), **or** an assigned passenger at the current floor wants the current direction (that passenger then boards in the same tick; see AMB-31). Assigned passengers at the current floor who want the opposite direction keep waiting.
2. **Reverse** if rule 1 does not apply and there are tasks behind, or an assigned passenger at the current floor wants the opposite direction. After reversing, such passengers board in the same tick.
3. **Become `IDLE`** if the elevator has no onboard passengers and no assigned passengers.
4. **Leaving `IDLE`:** if an assigned passenger is waiting at the current floor, adopt that passenger's direction (if several, the earliest in FIFO order); otherwise, adopt the direction toward the pickup floor of the earliest-assigned passenger.

Example: an `IDLE` elevator at floor 1 is assigned a passenger at T=0 travelling 5→1. It moves up and reaches floor 5 at T=4. At T=4 step 4 it has no task above, so it reverses to `DOWN`, and the passenger boards at T=4 (wait time 4), not at T=5.

The precise route/stop-selection procedure that implements these rules consistently for all three scheduling strategies is a System Design detail. It must preserve assignment locking, capacity reservations, direction compatibility, and eventual service.

### 2.5 Idle Behavior

When an elevator has no remaining committed tasks, it enters `IDLE` and stays at its current floor. It does not return to floor 1 and does not perform autonomous parking/repositioning.

---

## 3. Time Model and Tick Semantics

### 3.1 Tick Event Order

For each simulation time `T`, process events in this order:

1. **Ingest requests:** Read all input requests whose `time == T`, in their original input order.
2. **Assign passengers:** Attempt to assign passengers using the selected scheduling strategy and the common eligibility/capacity rules, in strict FIFO order: first the passengers already in the shared waiting queue (in queue order), then the requests ingested at this tick (in input order). Passengers who still cannot be assigned remain in (or join the tail of) the shared waiting queue. Assignment runs before unloading, so it sees capacity as of the start of the tick: capacity freed by alighting at tick `T` becomes available for assignment at `T+1` (it is immediately usable for boarding already-assigned passengers at `T`). This can add one tick of wait for queued passengers and is an accepted simplification.
3. **Unload passengers:** At each elevator's current floor, unload all onboard passengers whose destination is that floor.
4. **Update direction:** Each elevator re-evaluates its direction (keep / reverse / become `IDLE` / adopt a direction from `IDLE`) according to the rules in §2.4. This happens before loading so that a passenger at a turnaround floor, or at the floor of an `IDLE` elevator, can board in the same tick.
5. **Load passengers:** Board eligible assigned passengers waiting at that floor, subject to direction and capacity rules.
6. **Log positions:** Record every elevator's current floor for timestamp `T`. This is the position at the start of the tick, before movement.
7. **Check termination:** If the termination conditions in §6 are met, end the simulation now. Because this check runs after logging, the last row of the position log is exactly the tick of the final drop-off (no missing row, no extra row).
8. **Move elevators:** Each moving elevator moves at most one floor during interval `[T, T+1)`.
9. **Advance time:** Continue with `T+1`.

Steps 1–7 are instantaneous logical steps that all occur at time `T` and consume no simulation time (consistent with SC-9). Only step 8 (movement) consumes time: one floor per tick.

If an elevator arrives at a floor during `[T, T+1)`, it can unload or load passengers during event processing at `T+1`, not during tick `T`.

### 3.2 Same-Tick Pickup

A passenger request arriving at time `T` may be assigned and board at time `T` if an eligible elevator is already at the origin floor and all direction/capacity conditions are satisfied. In that case, `wait_time = 0`.

### 3.3 Time Definitions

For each completed passenger:

- `request_time`: the time at which the request arrives.
- `pickup_time`: the time at which the passenger actually boards the assigned elevator.
- `dropoff_time`: the time at which the elevator reaches the passenger's destination and the passenger immediately alights.

The metrics are:

```text
wait_time   = pickup_time - request_time
travel_time = dropoff_time - pickup_time
total_time  = dropoff_time - request_time

total_time = wait_time + travel_time
```

Example: request at `T=0`, pickup at `T=3`, dropoff at `T=8` gives wait time 3, travel time 5, and total time 8.

### 3.4 Position Log Sampling

The position log records positions at the start of every tick, before movement:

- `T=0` records the configured initial positions (all elevators at floor 1).
- Movement during `[T, T+1)` is reflected in the row for `T+1`.

---

## 4. Scheduling Algorithms

### 4.1 Required Algorithms

All three algorithms below must be implemented and selectable during startup configuration:

1. **Round Robin**
2. **Nearest Car**
3. **Zone-based**

The selected algorithm is used for the entire simulation run. The three algorithms share the same simulation engine and must obey the same passenger lifecycle, capacity reservation, direction, movement, and termination rules.

### 4.2 Common Scheduling Constraints

Regardless of strategy:

- **Assignment eligibility is capacity only:** an elevator is eligible for a passenger if and only if it can reserve one capacity unit (`onboard_count + reserved_count < max_capacity`). Direction, position, and existing tasks never make an elevator ineligible.
- Strategies may use direction, position, and committed tasks as a **cost / preference** for choosing among eligible elevators (e.g., Nearest Car), but not as a hard filter.
- Direction rules (§2.4) are enforced by routing and boarding, not by assignment: an assigned opposite-direction passenger is picked up after the elevator finishes its current-direction tasks and reverses.
- Do not reassign a passenger after assignment.
- Do not use future requests to make a decision.
- Ensure accepted passengers are eventually served.
- When candidates have equal scheduling cost / priority, choose the elevator with the smaller Elevator ID.

### 4.3 Strategy-Specific Behavior

| Strategy | Required behavior | Notes |
|---|---|---|
| Round Robin | Examine elevators in cyclic order and select the first elevator that satisfies the common eligibility and capacity constraints. Skip ineligible or full/reserved elevators. | Exact pointer advancement semantics should be finalized in System Design and covered by tests. |
| Nearest Car | Select the eligible elevator with the lowest estimated pickup cost/time. | The estimate must account for more than raw floor distance: current position, direction, committed tasks/route, and capacity eligibility matter. Exact cost calculation is a System Design detail. |
| Zone-based | Prefer the elevator associated with the zone containing the passenger's **destination floor**. | Floors are automatically partitioned into one contiguous zone per elevator (see below). If the zone elevator has no capacity, a fallback elevator is used so that a busy zone elevator never causes starvation (fallback policy: System Design). |

**Zone partitioning (confirmed):** zones are computed automatically at startup from the configured floor count `N` and elevator count `M`, and stay fixed for the run. With `base = N // M` and `r = N % M`, elevators `E1..Er` each get `base + 1` floors and the rest get `base` floors, assigned as contiguous bands from the lowest floor upward. Example: N=60, M=3 → E1: 1–20, E2: 21–40, E3: 41–60. If `M > N`, elevators beyond the N-th get an empty zone and serve only as fallback.

**Zone key (confirmed):** a passenger belongs to the zone of their destination floor. Known effect: all trips down to the lobby (destination floor 1) map to E1, so down-peak traffic concentrates on E1 and relies on the fallback. This is accepted and must be documented in the README.

A common scheduling-strategy interface (for example, a `SchedulingStrategy` abstraction with separate Round Robin, Nearest Car, and Zone-based implementations) is the recommended architecture. This is a design recommendation rather than a separately confirmed assignment requirement.

---

## 5. Input Validation and Error Handling

### 5.1 Startup Configuration Errors

Validate global configuration before creating/running the simulation. Examples of invalid configuration include:

- Elevator count is not a positive integer.
- Floor count is not an integer ≥ 2. (With N = 1 every request would have `source == dest` and be rejected.)
- Maximum capacity is not a positive integer.
- The selected scheduling algorithm is not one of the supported algorithms.
- Required configuration values are missing or malformed.
- The request input file cannot be read, or its header is not exactly `time,id,source,dest`.
- The request input file is empty: zero bytes, or a header with no data rows.

If global configuration is invalid, print a clear error and terminate startup. Do not begin the simulation.

### 5.2 Invalid Passenger Requests

Invalid individual requests must be rejected individually; they must not terminate the entire program or prevent other valid requests from being processed.

Examples include:

- Negative request time.
- Origin or destination outside the configured floor range.
- `source == dest`.
- Request time greater than the configured maximum tick (default 10,000; see §6).
- Request time earlier than the previous **accepted** row's time (out of order). The comparison baseline is the maximum time among accepted rows; a rejected row never updates this baseline.
- Duplicate passenger ID: the first **accepted** occurrence is kept; every later row with the same ID is rejected. (If an earlier row with that ID was itself rejected for another reason, it does not reserve the ID.)
- Malformed row: missing or extra columns, empty ID, or a `time`/`source`/`dest` value that is not an integer.

For each rejected request, record the request details and a clear rejection reason. Continue processing the remaining valid requests. Input order is not automatically repaired by sorting.

Row-level errors reject only that row; file-level errors (unreadable file, wrong header) are startup errors handled as in §5.1.

**Note on the PDF sample input:** the sample contains `0,passenger1,1,51`, so any run using it must configure N ≥ 51; otherwise that row is rejected as out of range. Test data and README examples must use a compatible floor count.

If the file contains data rows but **all** of them are rejected, this is not a startup error: the simulation runs with zero accepted passengers, the rejected-requests CSV is written as usual (so the user can see every rejection reason), the position log contains only the `T=0` row, and all statistics are reported as N/A.

---

## 6. Simulation Lifecycle and Termination

The simulation terminates only when:

1. All input requests have been examined (including invalid requests that have been rejected).
2. No accepted passenger remains waiting for assignment or pickup.
3. No accepted passenger remains onboard.
4. All accepted passenger requests have reached `COMPLETED`.

The simulation must not stop merely because the input file has been exhausted. It must continue advancing ticks until all accepted passengers have been delivered.

An idle elevator does not need to return to a designated floor before termination.

The termination check runs at tick step 7 (after logging positions, before movement); see §3.1.

**Maximum-tick safety guard:** the simulation enforces an absolute upper bound on simulation time, default 10,000 ticks (configurable at startup). Request rows whose time exceeds this bound are rejected during input validation (§5.2). Under correct behavior it is never reached. If it is reached, the program stops with a clear error indicating a probable scheduling/routing bug (e.g., starvation or oscillation), instead of running forever. This guard exists to surface defects during testing, not to handle input conditions.

---

## 7. Output and Reporting

The agreed output approach is terminal summaries plus three CSV files.

### 7.1 Terminal Output

Display at least:

- Startup configuration, including elevator count, floor count, capacity, and selected scheduling algorithm.
- Final simulation summary and passenger time statistics.
- Number of rejected requests (and useful rejection information).

### 7.2 CSV Files

**1. Elevator Position Log CSV**

- One row per timestamp, beginning at `T=0`.
- One position column per elevator, named `E1, E2, …, EM` after the elevator IDs (columns: `time,E1,E2,…`).
- Positions are sampled at the start of each tick, before movement.

**2. Passenger Statistics CSV**

For each completed passenger, include:

- Passenger ID
- Request Time
- Pickup Time
- Dropoff Time
- Wait Time
- Travel Time
- Total Time

**3. Rejected Requests CSV**

For each rejected request, include:

- Passenger ID / available identifying input
- Original request fields
- Rejection reason

Exact filenames and output-directory conventions are implementation details.

### 7.3 Required Summary Statistics

Report minimum, maximum, and average for each of:

| Metric | Minimum | Maximum | Average |
|---|---:|---:|---:|
| Wait Time | Required | Required | Required |
| Total Time | Required | Required | Required |
| Travel Time | Confirmed additional reporting | Confirmed additional reporting | Confirmed additional reporting |

Average passenger total time is the primary metric when comparing the three scheduling algorithms. Average wait time, maximum wait time, and maximum total time are useful secondary observations. No P50/P90/P95/P99 percentile statistics are required.

If there are no completed passengers, the implementation must avoid division-by-zero and report the statistics as unavailable / not applicable.

---

## 8. Ambiguity Resolution Summary

All 32 clarification items have been discussed. The decisions below are the agreed requirements baseline. Items marked **Needs Design** are not unresolved user choices about the high-level requirement; they identify implementation details that still need a deterministic design.

| ID | Area | Confirmed decision |
|---|---|---|
| AMB-01 | Tick event order | Ingest requests → assign → unload → update direction → load → log positions → check termination → move → advance time. Only movement consumes time. |
| AMB-02 | Boarding/alighting duration | Boarding and alighting are instantaneous; no time cost. One floor of movement takes one tick. |
| AMB-03 | Time definitions | `wait = pickup - request`; `travel = dropoff - pickup`; `total = dropoff - request`. |
| AMB-04 | Same-tick pickup | A request may be picked up at its arrival tick if an eligible elevator is already at the origin. |
| AMB-05 | Position log timing | Log at the start of each tick, before movement. |
| AMB-06 | Reassignment | Assignment is locked; no automatic reassignment. |
| AMB-07 | Full elevator at pickup | Prevented by capacity reservation at assignment time. |
| AMB-08 | Capacity reservation | Maintain `onboard_count + reserved_count <= max_capacity`. |
| AMB-09 | Direction logic | Board only same-direction passengers; complete current-direction committed tasks before reversing. |
| AMB-10 | Unload/load order | Unload first, then load at the same floor. |
| AMB-11 | Initial positions | All elevators start at floor 1 in `IDLE`. |
| AMB-12 | Idle behavior | Stay at the last floor where the elevator completed its task; no automatic return or parking. |
| AMB-13 | Floor numbering | Floors are consecutive integers from 1 through N. |
| AMB-14 | Input ordering | Input must be non-decreasing by request time; same-time requests retain original file order. Do not sort automatically. |
| AMB-15 | Invalid input | Reject invalid individual requests and continue; invalid global startup configuration terminates startup. |
| AMB-16 | Termination | Finish only after all accepted requests have been served and all accepted passengers are completed. |
| AMB-17 | Tie-breaking | Choose the elevator with the smaller Elevator ID when candidates tie. |
| AMB-18 | Optimization target | Average passenger total time is the primary objective; wait/total maximums and average wait are secondary observations. No starvation is allowed. |
| AMB-19 | Intermediate stops | Intermediate same-direction pickup and destination drop-off stops are allowed, subject to capacity and direction rules. |
| AMB-20 | Output format | Terminal summary plus position-log, passenger-statistics, and rejected-requests CSV files. |
| AMB-21 | Travel-time statistics | Also report min, max, and average travel time. |
| AMB-22 | Percentile statistics | Do not add P50/P90/P95/P99 statistics; they are not required by the assignment. |
| AMB-23 | Assignment timing when capacity is unavailable | Requests are never rejected for lack of capacity. If no elevator can reserve capacity, the passenger waits unassigned in a shared FIFO queue and is assigned later to whichever elevator first has capacity. This intentionally deviates from the PDF's "immediately assigns" wording and is documented in the README. |
| AMB-24 | Assignment eligibility | An elevator is eligible for assignment if and only if it can reserve capacity. Direction is not an assignment filter; it may only affect a strategy's cost/preference, and is enforced during routing and boarding. Together with the strict FIFO queue (AMB-23), this avoids head-of-line blocking. |
| AMB-25 | Direction update | Direction is re-evaluated at each tick after unloading and before loading, instantaneously (no time cost): keep direction while tasks remain ahead; otherwise reverse if tasks remain behind or an assigned opposite-direction passenger waits at the current floor; otherwise become `IDLE`. An `IDLE` elevator adopts the direction of the earliest assigned passenger at its floor, else heads toward the earliest assigned pickup. Ensures turnaround-floor and same-tick `IDLE` pickups board without an extra tick. |
| AMB-26 | Capacity reservation trade-off | Keep reservation at assignment time (`onboard + reserved <= capacity`) despite its conservatism. Document the efficiency cost in the README; interval-based reservation is a future improvement. |
| AMB-27 | Input validation details | Out-of-order rows are rejected against the max time of accepted rows (rejected rows do not move the baseline); duplicate IDs keep the first occurrence; malformed rows are rejected individually; unreadable file or wrong header is a startup error; floor count must be ≥ 2. PDF sample input requires N ≥ 51. |
| AMB-28 | Termination, safety guard, empty input | Termination is checked after logging and before movement, so the last log row equals the final drop-off tick. A max-tick guard (absolute limit, default 10,000, configurable) aborts with an error if exceeded (bug detection only); rows with time above the limit are rejected at load. An empty input file (zero bytes or header only) is a startup error. A file whose rows are all rejected runs with zero passengers, writes the rejected CSV, and reports statistics as N/A. |
| AMB-29 | Elevator count and IDs | Elevator count is any positive integer (no hard upper bound). Elevator IDs are `1..M`; position log columns are `E1..EM`. |
| AMB-30 | Assignment capacity timing | Assignment uses capacity as of the start of the tick (before unloading). Capacity freed at tick `T` is assignable from `T+1`. Accepted simplification. |
| AMB-31 | Direction rule gap: same-direction passenger at current floor | If an elevator's only remaining task is an assigned passenger at the current floor who wants the elevator's current direction, the elevator keeps its direction and the passenger boards in the same tick. Extends rule 1 of the direction update rules (§2.4). Affects routing only; assignment eligibility is unchanged (capacity only). |
| AMB-32 | Zone-based partitioning and key | Automatic contiguous even partitioning, one zone per elevator, fixed for the run (`base = N // M`, first `N % M` elevators get one extra floor). A passenger's zone is determined by the destination floor. Down-to-lobby trips concentrate on E1; accepted and documented in the README. |

---

## 9. Remaining Design Work Before Implementation

The requirements clarification is complete at the high level. The following details should be resolved during System Design before coding:

- [ ] Decide how the startup configuration is provided: interactive prompts, command-line arguments, or a configuration file.
- [ ] Define the Zone-based fallback policy in enough detail to guarantee eventual service.
- [ ] Define the exact Nearest Car pickup-cost calculation using elevator position, direction, committed route, and capacity.
- [ ] Define Round Robin pointer advancement semantics.
- [ ] Define the deterministic route/stop-selection algorithm that implements the confirmed direction and intermediate-stop rules (direction update rules are fixed in §2.4 / AMB-25).
- [ ] Define exact CSV filenames, output directory, and column naming for the passenger-statistics and rejected-requests CSVs (position-log columns are fixed in §7.2).
- [ ] Convert the confirmed rules into acceptance criteria and automated test scenarios, especially boundary cases involving same-tick events, capacity reservations, direction reversals, simultaneous requests, and termination.

## 10. Scope Boundaries

The following are not part of the committed first-version scope unless explicitly added later:

- Express elevators that skip floors.
- Automatic idle-elevator repositioning / parking.
- Multiple passengers represented by a single request row.
- Basement floors or non-consecutive/special floor numbering.
- Percentile statistics (P50/P90/P95/P99).
- Real-time clock synchronization.
- Predictive scheduling based on future requests.
- Interval-based (ride-overlap) capacity reservation; listed as a README future improvement (see §2.3).

The assignment's bonus section mentions express elevators and fairness/efficiency exploration as optional ideas. They are not required for this implementation baseline.
