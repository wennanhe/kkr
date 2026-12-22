import pytest

from elevator_sim.elevator import Elevator
from elevator_sim.models import Direction, Passenger, PassengerState


def passenger(pid, source, dest, t=0):
    return Passenger(pid, t, source, dest)


def car(floor=1, direction=Direction.IDLE, capacity=4, onboard=(), assigned=()):
    e = Elevator(1, capacity, floor)
    e.direction = direction
    for p in onboard:
        p.state = PassengerState.ONBOARD
        e.onboard.append(p)
    for p in assigned:
        e.assign(p, 0)
    return e


# ----- capacity -----------------------------------------------------------------
def test_capacity_counts_reservations_and_onboard():
    e = car(capacity=2, onboard=[passenger("a", 1, 5)])
    assert e.has_capacity()
    e.assign(passenger("b", 3, 6), 0)
    assert not e.has_capacity()
    with pytest.raises(RuntimeError):
        e.assign(passenger("c", 3, 6), 0)


def test_board_and_alight_transitions():
    p = passenger("a", 1, 3)
    e = car(capacity=1, assigned=[p])
    assert (e.onboard_count, e.reserved_count) == (0, 1)
    e.update_direction()
    assert e.load(0) == [p] and (e.onboard_count, e.reserved_count) == (1, 0)
    assert p.state is PassengerState.ONBOARD and p.pickup_time == 0
    e.move(); e.move()
    assert e.unload(2) == [p] and e.onboard_count == 0
    assert p.state is PassengerState.COMPLETED and p.dropoff_time == 2


# ----- direction rules (requirements §2.4, AMB-25, AMB-31) -----------------------
def test_rule3_no_tasks_becomes_idle():
    e = car(direction=Direction.UP)
    e.update_direction()
    assert e.direction == Direction.IDLE


def test_rule4_idle_adopts_direction_of_passenger_here():
    e = car(floor=5, assigned=[passenger("far", 9, 10), passenger("here", 5, 1)])
    e.update_direction()
    assert e.direction == Direction.DOWN


def test_rule4_idle_heads_to_earliest_assigned_pickup():
    e = car(floor=5, assigned=[passenger("first", 2, 9), passenger("second", 8, 9)])
    e.update_direction()
    assert e.direction == Direction.DOWN


def test_rule1_keeps_direction_with_task_ahead_and_opposite_passenger_waits():
    waiting = passenger("down", 5, 1)
    e = car(floor=5, direction=Direction.UP, onboard=[passenger("o", 2, 9)], assigned=[waiting])
    e.update_direction()
    assert e.direction == Direction.UP
    assert e.load(0) == []          # opposite-direction passenger does not board


def test_rule1_same_direction_passenger_here_is_last_task_keeps_direction():
    p = passenger("up", 5, 9)       # AMB-31
    e = car(floor=5, direction=Direction.UP, assigned=[p])
    e.update_direction()
    assert e.direction == Direction.UP
    assert e.load(4) == [p]


def test_rule2_reverses_for_opposite_passenger_here():
    p = passenger("down", 5, 1)
    e = car(floor=5, direction=Direction.UP, assigned=[p])
    e.update_direction()
    assert e.direction == Direction.DOWN
    assert e.load(4) == [p]


def test_rule2_reverses_for_pickup_behind():
    e = car(floor=7, direction=Direction.UP, assigned=[passenger("b", 2, 4)])
    e.update_direction()
    assert e.direction == Direction.DOWN


def test_move_respects_direction():
    e = car(floor=5, direction=Direction.DOWN)
    e.move()
    assert e.floor == 4 and e.floors_travelled == 1
    e.direction = Direction.IDLE
    e.move()
    assert e.floor == 4 and e.floors_travelled == 1
