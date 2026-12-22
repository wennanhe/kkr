"""Scenario tests with exact expected timelines (system design §12.2)."""

import pytest

from elevator_sim.config import SimulationConfig
from elevator_sim.errors import SimulationGuardError
from elevator_sim.metrics import summarize
from elevator_sim.request_loader import validate_rows
from elevator_sim.simulation import Simulation

from conftest import run_sim

ALGORITHMS = ["ROUND_ROBIN", "NEAREST_CAR", "ZONE_BASED"]
PDF_SAMPLE = [(0, "passenger1", 1, 51), (0, "passenger2", 1, 37), (10, "passenger3", 20, 1)]


def times(p):
    return (p.assign_time, p.pickup_time, p.dropoff_time)


def test_scn1_same_tick_pickup():
    run = run_sim([(0, "q", 1, 10)])
    q = run.by_id["q"]
    assert times(q) == (0, 0, 9)
    assert q.wait_time == 0 and q.travel_time == 9 and q.total_time == 9


def test_scn2_turnaround_boards_without_extra_tick():
    p = run_sim([(0, "p", 5, 1)]).by_id["p"]
    assert times(p) == (0, 4, 8)
    assert (p.wait_time, p.travel_time, p.total_time) == (4, 4, 8)


def test_scn3_capacity_reservation_example():
    run = run_sim([(0, "A", 10, 12), (0, "B", 10, 12), (0, "C", 1, 5)], capacity=2)
    assert times(run.by_id["A"]) == (0, 9, 11)
    assert times(run.by_id["B"]) == (0, 9, 11)
    assert times(run.by_id["C"]) == (12, 23, 27)
    assert run.by_id["C"].total_time == 27


def test_scn4_fifo_assignment_order():
    rows = [(0, "a", 1, 3), (0, "b", 1, 3), (0, "c", 1, 3)]
    run = run_sim(rows, capacity=1)
    assert [run.by_id[x].assign_time for x in "abc"] == [0, 3, 8]


def test_scn5_freed_capacity_is_assignable_next_tick():
    run = run_sim([(0, "a", 1, 3), (0, "b", 1, 3)], capacity=1)
    assert run.by_id["b"].assign_time == run.by_id["a"].dropoff_time + 1


def test_scn6_opposite_direction_passenger_is_served_after_reversal():
    run = run_sim([(0, "a", 1, 10), (1, "b", 5, 2)])
    assert run.by_id["a"].dropoff_time == 9
    assert times(run.by_id["b"]) == (1, 14, 17)


def test_scn7_intermediate_same_direction_pickup_costs_nothing():
    run = run_sim([(0, "a", 1, 10), (1, "b", 5, 8)])
    assert run.by_id["a"].dropoff_time == 9
    assert times(run.by_id["b"]) == (1, 4, 7)


def test_scn8_idle_gap_logs_every_tick():
    run = run_sim([(5, "late", 1, 3)])
    assert [t for t, _ in run.log] == list(range(0, 8))
    assert all(floors == [1] for t, floors in run.log if t <= 5)
    assert times(run.by_id["late"]) == (5, 5, 7)


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_scn9_last_log_row_is_final_dropoff(algorithm):
    run = run_sim(PDF_SAMPLE, elevators=3, floors=60, capacity=8, algorithm=algorithm)
    last_dropoff = max(p.dropoff_time for p in run.result.completed)
    assert run.log[-1][0] == last_dropoff == run.result.end_time


def test_scn10_zero_passengers():
    run = run_sim([], elevators=2)
    assert run.log == [(0, [1, 1])]
    assert run.result.end_time == 0 and run.result.completed == []
    assert all(not s.available for s in summarize([]).values())


def test_scn11_guard_fires():
    with pytest.raises(SimulationGuardError, match="max ticks"):
        run_sim([(0, "p", 1, 20)], max_ticks=5)


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_scn12_pdf_sample_is_complete_and_deterministic(algorithm):
    def once():
        run = run_sim(PDF_SAMPLE, elevators=3, floors=60, capacity=8, algorithm=algorithm)
        return run.log, sorted((p.id, times(p), p.elevator_id) for p in run.result.completed)

    first, second = once(), once()
    assert first == second
    assert len(first[1]) == 3


def test_scn13_request_beyond_max_ticks_rejected_others_complete():
    rows = [(2, ["0", "ok", "1", "4"]), (3, ["20000", "late", "1", "4"])]
    load = validate_rows(rows, floors=10, max_ticks=10_000)
    assert [r.reason for r in load.rejected] == ["request time 20000 exceeds max ticks 10000"]
    config = SimulationConfig(elevators=1, floors=10, capacity=2, algorithm="NEAREST_CAR")
    result = Simulation(config, load.accepted).run()
    assert [p.id for p in result.completed] == ["ok"]


def test_same_tick_request_goes_to_car_at_origin():
    # E1 idle at 1. A first passenger sends it up; at T=6 E2 (still at 1) is nearest for floor 1.
    run = run_sim([(0, "a", 1, 20), (6, "b", 1, 5)], elevators=2, floors=20)
    assert run.by_id["a"].elevator_id == 1
    assert run.by_id["b"].elevator_id == 2 and run.by_id["b"].wait_time == 0


def test_strategy_cannot_choose_ineligible_elevator():
    class Bad:
        name = "BAD"

        def __init__(self, sim):
            self.sim = sim

        def select(self, passenger, eligible, now):
            return next(e for e in self.sim.elevators if e not in eligible)

    config = SimulationConfig(elevators=2, floors=10, capacity=1, algorithm="ROUND_ROBIN")
    from conftest import make_passengers
    sim = Simulation(config, make_passengers([(0, "a", 1, 5), (0, "b", 1, 5)]))
    sim.strategy = Bad(sim)
    sim.elevators[0].capacity = 0
    with pytest.raises(RuntimeError, match="ineligible"):
        sim.run()
