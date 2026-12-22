"""A single elevator car: capacity bookkeeping, direction update, boarding and movement.

Routing is the same for every scheduling strategy (system design §7). It is a
LOOK-style sweep driven only by the direction update rules; there is no separate
"target floor" state.
"""

from __future__ import annotations

from typing import List

from .models import Direction, Passenger, PassengerState


class Elevator:
    """One elevator car and the passengers bound to it."""

    def __init__(self, elevator_id: int, capacity: int, floor: int = 1) -> None:
        """Create an idle elevator.

        Args:
            elevator_id: 1-based elevator ID.
            capacity: Maximum number of passengers (onboard plus reserved).
            floor: Starting floor. Defaults to 1.

        Returns:
            None.
        """
        self.id = elevator_id
        self.capacity = capacity
        self.floor = floor
        self.direction = Direction.IDLE
        self.assigned: List[Passenger] = []   # bound to this car, not boarded yet (assignment order)
        self.onboard: List[Passenger] = []    # boarding order
        self.floors_travelled = 0
        self.passengers_served = 0

    def __repr__(self) -> str:
        """Return a short debug string.

        Returns:
            A string with the ID, floor, direction, onboard count and reserved count.
        """
        return (
            f"Elevator(id={self.id}, floor={self.floor}, dir={self.direction.name}, "
            f"onboard={len(self.onboard)}, reserved={len(self.assigned)})"
        )

    # ----- capacity -------------------------------------------------------------
    @property
    def onboard_count(self) -> int:
        """Number of passengers inside the car.

        Returns:
            Length of ``onboard``.
        """
        return len(self.onboard)

    @property
    def reserved_count(self) -> int:
        """Number of assigned passengers who have not boarded yet.

        Returns:
            Length of ``assigned``.
        """
        return len(self.assigned)

    def has_capacity(self) -> bool:
        """Whether one more passenger can be assigned to this car.

        Capacity is reserved at assignment time, so boarding never overflows.

        Returns:
            True if onboard plus reserved passengers is below ``capacity``.
        """
        return self.onboard_count + self.reserved_count < self.capacity

    def is_busy(self) -> bool:
        """Whether the car has any work left.

        Returns:
            True if any passenger is onboard or assigned, otherwise False.
        """
        return bool(self.onboard or self.assigned)

    # ----- tick steps -----------------------------------------------------------
    def assign(self, passenger: Passenger, now: int) -> None:
        """Bind a passenger to this car and reserve one capacity unit (step 2).

        Args:
            passenger: The passenger to assign. Updated in place.
            now: Current tick, stored as the passenger's ``assign_time``.

        Returns:
            None.

        Raises:
            RuntimeError: If the car has no free capacity.
        """
        if not self.has_capacity():
            raise RuntimeError(f"elevator {self.id} has no capacity to reserve")
        # Mark the passenger as bound to this car and record when.
        passenger.state = PassengerState.ASSIGNED
        passenger.elevator_id = self.id
        passenger.assign_time = now
        # Adding to ``assigned`` is what reserves the capacity unit.
        self.assigned.append(passenger)

    def unload(self, now: int) -> List[Passenger]:
        """Step 3: everyone whose destination is this floor alights.

        Args:
            now: Current tick, stored as each passenger's ``dropoff_time``.

        Returns:
            The passengers who alighted, in boarding order.
        """
        # Step 1: find onboard passengers whose destination is the current floor.
        leaving = [p for p in self.onboard if p.dest == self.floor]
        # Step 2: remove them from the car and mark them completed.
        for p in leaving:
            self.onboard.remove(p)
            p.dropoff_time = now
            p.state = PassengerState.COMPLETED
        # Step 3: update the per-car statistic.
        self.passengers_served += len(leaving)
        return leaving

    def update_direction(self) -> None:
        """Step 4: keep / reverse / become IDLE / leave IDLE (requirements §2.4, AMB-25, AMB-31).

        Rules:
            1. Keep the direction while there is work ahead or a passenger here
               wants to travel that way.
            2. Otherwise reverse.
            3. With no work at all, become IDLE.
            4. When IDLE with work, start towards the first assigned passenger.

        Returns:
            None. ``self.direction`` is updated in place.

        Raises:
            AssertionError: If rule 2 applies but no work exists in the opposite
                direction (an invariant violation).
        """
        # Rule 3: no onboard or assigned passengers -> stop.
        if not self.is_busy():
            self.direction = Direction.IDLE                                   # rule 3
            return

        # Rule 4: leaving IDLE.
        if self.direction == Direction.IDLE:                                  # rule 4
            here = [p for p in self.assigned if p.source == self.floor]
            if here:
                # Someone is waiting on this floor: take their travel direction.
                self.direction = here[0].direction
            else:
                # Otherwise head towards the first assigned passenger's origin.
                first = self.assigned[0]
                self.direction = Direction.UP if first.source > self.floor else Direction.DOWN
            return

        # Rule 1: keep going while there is work ahead or a same-direction pickup here.
        current = self.direction
        if self._has_task_ahead(current) or self._waiting_here(current):     # rule 1
            return
        opposite = Direction(-current)
        # Rule 2. INV-4 guarantees no onboard destination lies behind, so the remaining
        # work must be pickups behind or passengers here who want the opposite direction.
        assert self._has_task_ahead(opposite) or self._waiting_here(opposite), self
        self.direction = opposite

    def load(self, now: int) -> List[Passenger]:
        """Step 5: assigned passengers at this floor travelling in the car's direction board.

        Args:
            now: Current tick, stored as each passenger's ``pickup_time``.

        Returns:
            The passengers who boarded, in assignment order. Empty if the car is IDLE.
        """
        # An idle car has no direction, so nobody can board.
        if self.direction == Direction.IDLE:
            return []
        # Step 1: select assigned passengers on this floor going the car's way.
        boarding = [
            p for p in self.assigned
            if p.source == self.floor and p.direction == self.direction
        ]
        # Step 2: move them from ``assigned`` to ``onboard`` and record pickup.
        for p in boarding:
            # Never fails for capacity: each boarding passenger already holds a reservation.
            self.assigned.remove(p)
            self.onboard.append(p)
            p.pickup_time = now
            p.state = PassengerState.ONBOARD
        return boarding

    def move(self) -> None:
        """Step 8: at most one floor per tick.

        Moves one floor in the current direction and counts it. Does nothing when IDLE.

        Returns:
            None.
        """
        if self.direction != Direction.IDLE:
            self.floor += int(self.direction)
            self.floors_travelled += 1

    # ----- helpers --------------------------------------------------------------
    def task_floors(self) -> List[int]:
        """Onboard destinations and assigned pickup floors.

        Returns:
            A list of floors this car still has to visit (may contain duplicates).
        """
        return [p.dest for p in self.onboard] + [p.source for p in self.assigned]

    def _has_task_ahead(self, direction: Direction) -> bool:
        """Whether any task floor lies strictly ahead in ``direction``.

        Args:
            direction: ``Direction.UP`` or ``Direction.DOWN``.

        Returns:
            True if some task floor is beyond the current floor in that direction.
        """
        step = int(direction)
        return any((f - self.floor) * step > 0 for f in self.task_floors())

    def _waiting_here(self, direction: Direction) -> bool:
        """Whether an assigned passenger on this floor wants to travel in ``direction``.

        Args:
            direction: ``Direction.UP`` or ``Direction.DOWN``.

        Returns:
            True if such a passenger exists, otherwise False.
        """
        return any(p.source == self.floor and p.direction == direction for p in self.assigned)
