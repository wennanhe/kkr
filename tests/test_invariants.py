"""Randomized stress tests: invariants INV-1 … INV-6 every tick, and eventual service (BO-1)."""

import random

import pytest

from elevator_sim.models import Direction, PassengerState

from conftest import run_sim

ALGORITHMS = ["ROUND_ROBIN", "NEAREST_CAR", "ZONE_BASED"]
SEEDS = range(150)


def random_case(seed):
    rng = random.Random(seed)
    elevators = rng.randint(1, 6)
    floors = rng.randint(2, 40)
    capacity = rng.randint(1, 5)
    rows, t = [], 0
    for k in range(rng.randint(0, 80)):
        t += rng.choice([0, 0, 0, 1, 2, 5])
        if rng.random() < 0.4:      # lobby-heavy traffic, both up-peak and down-peak
            source, dest = (1, rng.randint(2, floors)) if rng.random() < 0.5 else (rng.randint(2, floors), 1)
        else:
            source, dest = rng.randint(1, floors), rng.randint(1, floors)
        if source != dest:
            rows.append((t, f"p{k}", source, dest))
    return rows, elevators, floors, capacity


def check_invariants(sim, expected_total):
    total = 0
    for e in sim.elevators:
        assert e.onboard_count + e.reserved_count <= e.capacity                     # INV-1
        assert 1 <= e.floor <= sim.config.floors                                    # INV-2
        assert (e.direction == Direction.IDLE) == (not e.onboard and not e.assigned)  # INV-3
        for p in e.onboard:                                                         # INV-4
            assert (p.dest - e.floor) * int(e.direction) > 0
            assert p.state is PassengerState.ONBOARD and p.elevator_id == e.id
        for p in e.assigned:
            assert p.state is PassengerState.ASSIGNED and p.elevator_id == e.id
        total += len(e.onboard) + len(e.assigned)
    assert all(p.state is PassengerState.WAITING for p in sim.waiting)
    assert all(p.state is PassengerState.PENDING for p in sim.pending)
    total += len(sim.pending) + len(sim.waiting) + len(sim.completed)
    assert total == expected_total                                                  # INV-5


@pytest.mark.parametrize("algorithm", ALGORITHMS)
@pytest.mark.parametrize("seed", SEEDS)
def test_random_inputs(algorithm, seed):
    rows, elevators, floors, capacity = random_case(seed)

    def hook(sim):
        check_invariants(sim, len(rows))

    run = run_sim(rows, elevators=elevators, floors=floors, capacity=capacity,
                  algorithm=algorithm, tick_hook=hook)

    # INV-6: at most one floor per tick, and one log row per tick
    for (t0, f0), (t1, f1) in zip(run.log, run.log[1:]):
        assert t1 == t0 + 1
        assert all(abs(a - b) <= 1 for a, b in zip(f0, f1))

    # BO-1: everyone completed, times consistent, log ends at the final drop-off
    completed = run.result.completed
    assert len(completed) == len(rows)
    for p in completed:
        assert p.state is PassengerState.COMPLETED
        assert p.request_time <= p.assign_time <= p.pickup_time < p.dropoff_time
        assert p.wait_time + p.travel_time == p.total_time
    if completed:
        assert run.log[-1][0] == max(p.dropoff_time for p in completed)
