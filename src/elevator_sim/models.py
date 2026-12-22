"""Core data types: directions, passenger states, passengers and rejected rows (system design §4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum, auto
from typing import List, Optional


class Direction(IntEnum):
    """Travel direction of an elevator or passenger.

    The integer values let a direction be added to a floor number directly.
    """

    DOWN = -1
    IDLE = 0
    UP = 1


class PassengerState(Enum):
    """Lifecycle state of a passenger."""

    PENDING = auto()    # accepted, request time not reached yet
    WAITING = auto()    # ingested, in the shared FIFO queue, not bound to an elevator
    ASSIGNED = auto()   # bound to an elevator, waiting at the origin floor
    ONBOARD = auto()
    COMPLETED = auto()


@dataclass
class Passenger:
    """One accepted request and its progress through the simulation.

    Attributes:
        id: Passenger ID from the input file.
        request_time: Tick at which the request is made.
        source: Origin floor.
        dest: Destination floor.
        input_line: 1-based line number in the input CSV.
        state: Current lifecycle state.
        elevator_id: ID of the assigned elevator, or None.
        assign_time: Tick of assignment, or None.
        pickup_time: Tick of boarding, or None.
        dropoff_time: Tick of alighting, or None.
    """

    id: str
    request_time: int
    source: int
    dest: int
    input_line: int = 0                     # 1-based line number in the input CSV
    state: PassengerState = PassengerState.PENDING
    elevator_id: Optional[int] = None
    assign_time: Optional[int] = None
    pickup_time: Optional[int] = None
    dropoff_time: Optional[int] = None

    @property
    def direction(self) -> Direction:
        """Travel direction. Never IDLE because source != dest for every accepted request.

        Returns:
            ``Direction.UP`` if the destination is above the origin, else ``Direction.DOWN``.
        """
        return Direction.UP if self.dest > self.source else Direction.DOWN

    @property
    def wait_time(self) -> int:
        """Ticks between the request and boarding.

        Returns:
            ``pickup_time - request_time``.

        Raises:
            AssertionError: If the passenger has not boarded yet.
        """
        assert self.pickup_time is not None
        return self.pickup_time - self.request_time

    @property
    def travel_time(self) -> int:
        """Ticks spent inside the elevator.

        Returns:
            ``dropoff_time - pickup_time``.

        Raises:
            AssertionError: If the passenger has not boarded or not alighted yet.
        """
        assert self.pickup_time is not None and self.dropoff_time is not None
        return self.dropoff_time - self.pickup_time

    @property
    def total_time(self) -> int:
        """Ticks between the request and arrival.

        Returns:
            ``dropoff_time - request_time``.

        Raises:
            AssertionError: If the passenger has not alighted yet.
        """
        assert self.dropoff_time is not None
        return self.dropoff_time - self.request_time


@dataclass
class RejectedRow:
    """An input row that failed validation. Keeps the original strings for reporting.

    Attributes:
        line_number: 1-based line number in the input CSV.
        fields: The row's original (stripped) cell values.
        reason: Why the row was rejected.
    """

    line_number: int
    fields: List[str] = field(default_factory=list)
    reason: str = ""

    def field_or_empty(self, index: int) -> str:
        """Return one original field, or an empty string if the row is too short.

        Args:
            index: 0-based column index.

        Returns:
            The field value, or ``""`` when the row has fewer columns.
        """
        return self.fields[index] if index < len(self.fields) else ""
