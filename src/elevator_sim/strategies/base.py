"""Scheduling strategy interface (system design §8.1)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from ..config import SimulationConfig
from ..elevator import Elevator
from ..models import Passenger


class SchedulingStrategy(ABC):
    """Chooses which eligible elevator receives a passenger.

    The engine only passes elevators that can reserve capacity (AMB-24), sorted by ID,
    and never an empty list. Strategies must be deterministic and must not change
    elevator or passenger state; ties go to the smaller elevator ID (AMB-17).
    """

    name: str = ""

    def __init__(self, config: SimulationConfig) -> None:
        """Store the run configuration.

        Args:
            config: Validated run configuration.

        Returns:
            None.
        """
        self.config = config

    @abstractmethod
    def select(self, passenger: Passenger, eligible: List[Elevator], now: int) -> Elevator:
        """Pick the elevator that should serve ``passenger``.

        Args:
            passenger: The passenger at the head of the waiting queue.
            eligible: Elevators with free capacity, sorted by ID; never empty.
            now: Current tick.

        Returns:
            One elevator from ``eligible``.

        Raises:
            NotImplementedError: Always, in the base class; subclasses override it.
        """
        raise NotImplementedError
