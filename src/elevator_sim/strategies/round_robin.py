"""Round Robin (system design §8.2, D-02)."""

from __future__ import annotations

from typing import List

from ..elevator import Elevator
from ..models import Passenger
from .base import SchedulingStrategy


class RoundRobinStrategy(SchedulingStrategy):
    """Cycle through elevators; skip ineligible ones without consuming a turn.

    The pointer moves only on a successful assignment, to the elevator after the
    chosen one. Position and direction are ignored: this is the baseline.
    """

    name = "ROUND_ROBIN"

    def __init__(self, config) -> None:
        """Start the rotation at elevator 1.

        Args:
            config: Validated run configuration.

        Returns:
            None.
        """
        super().__init__(config)
        self.pointer = 0  # index of the next elevator to try; elevator id = index + 1

    def select(self, passenger: Passenger, eligible: List[Elevator], now: int) -> Elevator:
        """Return the next eligible elevator in rotation order.

        Args:
            passenger: The passenger to place (not used by this strategy).
            eligible: Elevators with free capacity.
            now: Current tick (not used by this strategy).

        Returns:
            The first eligible elevator at or after the pointer. The pointer then
            moves to the elevator after it.

        Raises:
            ValueError: If ``eligible`` is empty.
        """
        by_id = {e.id: e for e in eligible}
        count = self.config.elevators
        # Walk once around all elevators, starting at the pointer.
        for offset in range(count):
            index = (self.pointer + offset) % count
            chosen = by_id.get(index + 1)
            # Full elevators are skipped without using up their turn.
            if chosen is not None:
                self.pointer = (index + 1) % count
                return chosen
        raise ValueError("select() called with no eligible elevators")
