# `strategies` — scheduling algorithms

This folder contains the scheduling algorithms. A strategy answers one question: **which elevator should this passenger be assigned to?**

The engine (`simulation.py`) calls a strategy once per passenger, in FIFO order, and passes only the elevators that can still reserve a seat, sorted by ID. A strategy never sees a full elevator and never changes any elevator or passenger state; it just returns one of the elevators it was given. Ties always go to the smaller elevator ID, so every algorithm is deterministic. How the chosen elevator then moves is the same for every algorithm (`elevator.py`).

The algorithm is chosen at startup with `--algorithm ROUND_ROBIN | NEAREST_CAR | ZONE_BASED`.

## Files

| File | Purpose |
|---|---|
| `__init__.py` | Exports the strategy classes and provides `create_strategy(config)`, which builds the algorithm named in the configuration. |
| `base.py` | `SchedulingStrategy`: the abstract base class. Defines the single method every algorithm implements, `select(passenger, eligible, now) -> Elevator`, and the rules a strategy must follow. |
| `round_robin.py` | **Round Robin.** Hands passengers to elevators in turn (E1, E2, E3, E1, …). Full elevators are skipped without using up their turn; the pointer moves only after a successful assignment. Ignores position and direction, so it serves as the baseline for comparison. |
| `nearest_car.py` | **Nearest Car.** Picks the elevator that can board the passenger soonest. `estimate_pickup_cost()` estimates the ticks until boarding by following the elevator's current sweep: an idle car goes straight there; a car moving toward the passenger in the same direction picks them up on the way; otherwise the car must first finish its sweep and turn around once or twice. This function is also used by Zone-based as its fallback. |
| `zone_based.py` | **Zone-based.** `compute_zones()` splits floors 1..N into one contiguous zone per elevator (as evenly as possible, lowest zone to E1). A passenger goes to the elevator whose zone contains their **destination** floor. If that elevator is full, the passenger goes to the nearest eligible elevator, using the Nearest Car cost, so a busy zone never leaves anyone waiting. |

Algorithm details and the reasoning behind each choice: [`doc/system_design.md`](../../../doc/system_design.md) §8.
