import pytest

from elevator_sim.config import SimulationConfig
from elevator_sim.elevator import Elevator
from elevator_sim.models import Direction, Passenger, PassengerState
from elevator_sim.strategies import (
    NearestCarStrategy,
    RoundRobinStrategy,
    ZoneBasedStrategy,
    compute_zones,
    create_strategy,
    estimate_pickup_cost,
)


def cfg(algorithm, elevators=3, floors=60, capacity=4):
    return SimulationConfig(elevators=elevators, floors=floors, capacity=capacity, algorithm=algorithm)


def p(source, dest, pid="x"):
    return Passenger(pid, 0, source, dest)


def car(eid, floor, direction=Direction.IDLE, onboard_dests=(), capacity=4):
    e = Elevator(eid, capacity, floor)
    e.direction = direction
    for i, d in enumerate(onboard_dests):
        q = Passenger(f"o{eid}{i}", 0, floor, d, state=PassengerState.ONBOARD)
        e.onboard.append(q)
    return e


def test_factory():
    assert isinstance(create_strategy(cfg("round_robin")), RoundRobinStrategy)
    assert isinstance(create_strategy(cfg("NEAREST_CAR")), NearestCarStrategy)
    assert isinstance(create_strategy(cfg("ZONE_BASED")), ZoneBasedStrategy)


# ----- Round Robin (D-02) --------------------------------------------------------
def test_round_robin_cycles():
    rr = RoundRobinStrategy(cfg("ROUND_ROBIN"))
    cars = [car(i, 1) for i in (1, 2, 3)]
    assert [rr.select(p(1, 2), cars, 0).id for _ in range(4)] == [1, 2, 3, 1]


def test_round_robin_skips_ineligible_without_consuming_turn():
    rr = RoundRobinStrategy(cfg("ROUND_ROBIN"))
    e1, e2, e3 = car(1, 1), car(2, 1), car(3, 1)
    assert rr.select(p(1, 2), [e1, e2, e3], 0).id == 1
    assert rr.select(p(1, 2), [e1, e3], 0).id == 3     # E2 full: skipped
    assert rr.select(p(1, 2), [e1, e2, e3], 0).id == 1  # pointer after E3


# ----- Nearest Car cost (D-03, design §8.3 table) ---------------------------------
@pytest.mark.parametrize(
    "elevator, passenger, expected",
    [
        (car(1, 5), p(9, 2), 4),                                        # idle
        (car(1, 3, Direction.UP, [10]), p(6, 8), 3),                    # on the way
        (car(1, 3, Direction.UP, [10]), p(3, 8), 0),                    # here, same direction
        (car(1, 3, Direction.UP, [10]), p(6, 1), 11),                   # opposite: up to 10, back to 6
        (car(1, 3, Direction.UP, [10]), p(12, 1), 9),                   # opposite above the turn
        (car(1, 5, Direction.UP, [10]), p(2, 4), 13),                   # same dir behind: 5→10→2
        (car(1, 8, Direction.DOWN, [2]), p(5, 1), 3),                   # DOWN on the way
        (car(1, 8, Direction.DOWN, [2]), p(5, 9), 9),                   # DOWN opposite: 8→2→5
        (car(1, 4, Direction.DOWN, [2]), p(7, 1), 7),                   # DOWN same dir behind: 4→2→7 (turns at 7)
    ],
)
def test_nearest_car_cost(elevator, passenger, expected):
    assert estimate_pickup_cost(elevator, passenger) == expected


def test_nearest_car_cost_includes_assigned_passengers():
    e = car(1, 3, Direction.UP)
    e.assign(p(8, 15, "a"), 0)
    assert estimate_pickup_cost(e, p(6, 1)) == (15 - 3) + (15 - 6)


def test_idle_car_with_same_tick_assignment_is_not_treated_as_free():
    # E1 is still IDLE (direction not updated yet) but already holds a passenger 1->25.
    e = car(1, 1)
    e.assign(p(25, 1, "first"), 0)
    # Using its upcoming sweep (up to 25, back down): reach floor 20 going down = 24 + 5.
    assert estimate_pickup_cost(e, p(20, 1)) == (25 - 1) + (25 - 20)
    # A truly idle car at the same floor is cheaper, so the new request goes there.
    nc = NearestCarStrategy(cfg("NEAREST_CAR"))
    assert nc.select(p(20, 1), [e, car(2, 1)], 0).id == 2


def test_nearest_car_picks_lowest_cost_and_ties_go_to_smaller_id():
    nc = NearestCarStrategy(cfg("NEAREST_CAR"))
    near, far = car(1, 20), car(2, 4)
    assert nc.select(p(5, 9), [near, far], 0).id == 2
    assert nc.select(p(5, 9), [car(1, 3), car(2, 7)], 0).id == 1  # both cost 2


# ----- Zone-based (D-04 … D-06) ---------------------------------------------------
@pytest.mark.parametrize(
    "floors, elevators, expected",
    [
        (60, 3, [(1, 20), (21, 40), (41, 60)]),
        (10, 3, [(1, 4), (5, 7), (8, 10)]),
        (2, 3, [(1, 1), (2, 2), None]),
        (5, 1, [(1, 5)]),
    ],
)
def test_compute_zones(floors, elevators, expected):
    assert compute_zones(floors, elevators) == expected


def test_zone_uses_destination_floor():
    zb = ZoneBasedStrategy(cfg("ZONE_BASED"))
    cars = [car(1, 1), car(2, 1), car(3, 1)]
    assert zb.select(p(1, 51), cars, 0).id == 3
    assert zb.select(p(1, 25), cars, 0).id == 2
    assert zb.select(p(30, 1), cars, 0).id == 1     # down to lobby -> E1


def test_zone_fallback_uses_nearest_car_when_home_full():
    zb = ZoneBasedStrategy(cfg("ZONE_BASED"))
    e1, e2 = car(1, 40), car(2, 12)                 # E3 (home for dest 51) not eligible
    assert zb.select(p(10, 51), [e1, e2], 0).id == 2
