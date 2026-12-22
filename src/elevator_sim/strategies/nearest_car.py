"""Nearest Car (system design §8.3, D-03)."""

from __future__ import annotations

from typing import List

from ..elevator import Elevator
from ..models import Direction, Passenger
from .base import SchedulingStrategy


def estimate_pickup_cost(elevator: Elevator, passenger: Passenger) -> int:
    """Estimated ticks until `elevator` can board `passenger`, following its current LOOK sweep.

    Boarding and alighting take no time, so the estimate is pure floor distance along the
    sweep. It uses all known stops of the car to find where the sweep turns, which can
    slightly overestimate; this is accepted (deterministic and cheap).

    Args:
        elevator: The candidate elevator.
        passenger: The passenger to pick up.

    Returns:
        Estimated number of floors the car travels before it can board the passenger.
    """
    f, d = elevator.floor, elevator.direction
    s, pd = passenger.source, passenger.direction
    if d == Direction.IDLE:
        # Case 0: a truly idle car goes straight to the passenger.
        if not elevator.assigned:
            return abs(s - f)
        # A car that received passengers earlier in this same tick still shows IDLE,
        # because its direction is updated later (tick step 4). Treat it as already
        # moving in the direction it is about to take (direction rule 4), so its
        # committed stops count. Without this, several simultaneous requests would
        # all tie at the same cost and pile onto the lowest-numbered idle car.
        here = [p for p in elevator.assigned if p.source == f]
        if here:
            d = here[0].direction
        else:
            d = Direction.UP if elevator.assigned[0].source > f else Direction.DOWN

    # Collect every floor the car already has to visit; they decide where it turns.
    stops = [f]
    stops += [p.dest for p in elevator.onboard]
    stops += [p.source for p in elevator.assigned]
    stops += [p.dest for p in elevator.assigned]

    # Mirror a DOWN-moving car onto the UP case: multiply every floor by the direction sign.
    sign = int(d)
    f, s = f * sign, s * sign
    stops = [x * sign for x in stops]
    pd_rel = int(pd) * sign            # +1: passenger goes the car's way, -1: opposite
    hi, lo = max(stops), min(stops)

    # Case 1: same direction and ahead of the car.
    if pd_rel == 1 and s >= f:          # on the way
        return s - f
    # Case 2: opposite direction; the car turns at the furthest point, then comes back.
    if pd_rel == -1:                    # opposite direction: up to the turn, then back down to s
        top = max(hi, s)
        return (top - f) + (top - s)
    # Case 3: same direction but behind the car; it must turn twice.
    bottom = min(lo, s)                 # same direction but behind: two turns
    return (hi - f) + (hi - bottom) + (s - bottom)


class NearestCarStrategy(SchedulingStrategy):
    """Pick the elevator with the lowest estimated pickup cost."""

    name = "NEAREST_CAR"

    def select(self, passenger: Passenger, eligible: List[Elevator], now: int) -> Elevator:
        """Return the eligible elevator that can reach the passenger soonest.

        Args:
            passenger: The passenger to place.
            eligible: Elevators with free capacity.
            now: Current tick (not used by this strategy).

        Returns:
            The elevator with the smallest ``estimate_pickup_cost``; ties go to the
            smaller elevator ID.

        Raises:
            ValueError: If ``eligible`` is empty.
        """
        if not eligible:
            raise ValueError("select() called with no eligible elevators")
        return min(eligible, key=lambda e: (estimate_pickup_cost(e, passenger), e.id))
