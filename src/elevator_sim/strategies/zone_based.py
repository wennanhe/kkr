"""Zone-based (system design §8.4, D-04 … D-06, AMB-32)."""

from __future__ import annotations

from typing import List, Optional, Tuple

from ..elevator import Elevator
from ..models import Passenger
from .base import SchedulingStrategy
from .nearest_car import estimate_pickup_cost

Zone = Optional[Tuple[int, int]]


def compute_zones(floors: int, elevators: int) -> List[Zone]:
    """Split floors 1..N into one contiguous band per elevator, lowest band to E1.

    The first N % M elevators get one extra floor. If M > N, the extra elevators get
    no zone (None) and act only as fallback.

    Args:
        floors: Number of floors N.
        elevators: Number of elevators M.

    Returns:
        A list of length M; item i is ``(low, high)`` for elevator i + 1, or None.
    """
    base, extra = divmod(floors, elevators)
    zones: List[Zone] = []
    low = 1
    for index in range(elevators):
        # The first ``extra`` elevators take one extra floor each.
        size = base + (1 if index < extra else 0)
        zones.append((low, low + size - 1) if size > 0 else None)
        low += size
    return zones


class ZoneBasedStrategy(SchedulingStrategy):
    """Prefer the elevator whose zone contains the passenger's destination floor.

    If that elevator has no capacity, fall back to the Nearest Car cost among the
    eligible elevators, so a busy zone elevator never causes starvation.
    """

    name = "ZONE_BASED"

    def __init__(self, config) -> None:
        """Compute the zone of each elevator.

        Args:
            config: Validated run configuration.

        Returns:
            None.
        """
        super().__init__(config)
        self.zones = compute_zones(config.floors, config.elevators)

    def home_elevator_id(self, floor: int) -> int:
        """Return the ID of the elevator whose zone contains ``floor``.

        Args:
            floor: A floor number in 1..N.

        Returns:
            The 1-based elevator ID.

        Raises:
            ValueError: If no zone contains the floor.
        """
        for index, zone in enumerate(self.zones):
            if zone is not None and zone[0] <= floor <= zone[1]:
                return index + 1
        raise ValueError(f"floor {floor} is outside every zone")

    def select(self, passenger: Passenger, eligible: List[Elevator], now: int) -> Elevator:
        """Return the destination zone's elevator, or the nearest car if it is full.

        Args:
            passenger: The passenger to place.
            eligible: Elevators with free capacity.
            now: Current tick (not used by this strategy).

        Returns:
            The home elevator for the passenger's destination if eligible, otherwise
            the eligible elevator with the lowest pickup cost (ties to smaller ID).

        Raises:
            ValueError: If ``eligible`` is empty or the destination is outside every zone.
        """
        if not eligible:
            raise ValueError("select() called with no eligible elevators")
        # Step 1: find the elevator responsible for the destination floor.
        home = self.home_elevator_id(passenger.dest)
        # Step 2: use it if it still has capacity.
        for elevator in eligible:
            if elevator.id == home:
                return elevator
        # Step 3: otherwise fall back to Nearest Car to avoid starvation.
        return min(eligible, key=lambda e: (estimate_pickup_cost(e, passenger), e.id))
