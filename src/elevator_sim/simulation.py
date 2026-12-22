"""Simulation engine: clock, shared FIFO queue, tick order, termination (system design §6)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Callable, Deque, Iterable, List, Optional

from .config import SimulationConfig
from .elevator import Elevator
from .errors import SimulationGuardError
from .models import Passenger, PassengerState
from .strategies import SchedulingStrategy, create_strategy

PositionSink = Callable[[int, List[int]], None]
TickHook = Callable[["Simulation"], None]


@dataclass
class SimulationResult:
    """Outcome of one finished run.

    Attributes:
        end_time: Tick at which the simulation ended.
        completed: Passengers who arrived, in completion order.
        elevators: All elevators, holding their per-car statistics.
        peak_queue_length: Largest number of unassigned waiting passengers.
        peak_queue_time: First tick at which that peak was reached.
    """

    end_time: int
    completed: List[Passenger]
    elevators: List[Elevator]
    peak_queue_length: int
    peak_queue_time: int


class Simulation:
    """Runs one simulation. Each tick follows requirements §3.1 / AMB-01:

    1 ingest, 2 assign, 3 unload, 4 update direction, 5 load, 6 log positions,
    7 check termination, 8 move, 9 advance time. Only step 8 consumes time.
    """

    def __init__(
        self,
        config: SimulationConfig,
        passengers: Iterable[Passenger],
        strategy: Optional[SchedulingStrategy] = None,
        position_sink: Optional[PositionSink] = None,
        tick_hook: Optional[TickHook] = None,
    ) -> None:
        """Set up elevators, queues and the scheduling strategy.

        Args:
            config: Validated run configuration.
            passengers: Accepted passengers, ordered by non-decreasing request time.
            strategy: Scheduling strategy to use. Built from ``config`` when None.
            position_sink: Optional callback receiving ``(tick, floors)`` every tick.
            tick_hook: Optional callback receiving the simulation every tick
                (used by tests to check invariants).

        Returns:
            None.

        Raises:
            ValueError: If ``passengers`` is not ordered by request time.
        """
        # Validated run settings (elevator count, floors, capacity, algorithm, max ticks).
        # Used in run() for the max-tick guard (config.max_ticks); tests read config.floors.
        self.config = config

        # The scheduling algorithm that picks a car for each passenger. Built from
        # config.algorithm unless a strategy object is passed in (tests do that).
        # Used only in _assign(): self.strategy.select(passenger, eligible, t).
        self.strategy = strategy or create_strategy(config)

        # All cars, created at floor 1 and IDLE. Index i holds elevator ID i + 1.
        # Used in run() (unload / update direction / load / move each tick, position log),
        # _assign() (capacity filter), is_finished() and unfinished_count();
        # returned in SimulationResult for the per-car report in output.py.
        self.elevators = [Elevator(i + 1, config.capacity) for i in range(config.elevators)]

        # Accepted passengers whose request time has not arrived yet, in input order.
        # _ingest() pops them from the front when request_time == current tick, so the
        # engine never sees a future request. Also read by is_finished() and
        # unfinished_count() (the count in the max-tick error message).
        self.pending: Deque[Passenger] = deque(passengers)

        # Shared FIFO queue: ingested passengers not yet bound to a car (state WAITING).
        # _ingest() appends at the back; _assign() serves the front first (strict FIFO);
        # _track_queue() measures its length; is_finished() requires it to be empty;
        # unfinished_count() includes it.
        self.waiting: Deque[Passenger] = deque()

        # Passengers who have reached their destination, collected in run() from
        # elevator.unload(). Returned in SimulationResult; output.py writes them to
        # passenger_stats.csv and metrics.py computes the min / max / average times.
        self.completed: List[Passenger] = []

        # Current simulation tick. run() reads it at the start of each tick (t) and
        # increments it after movement (step 9). One tick = one floor of movement.
        self.time = 0

        # Optional callback(t, floors) called once per tick at step 6 (log positions).
        # cli.py passes a PositionLogWriter that writes elevator_positions.csv;
        # tests pass a function that collects the rows in a list.
        self.position_sink = position_sink

        # Optional callback(simulation) called once per tick after the position log.
        # Not used by the program itself; tests/test_invariants.py uses it to check the
        # invariants (capacity, floors, direction, passenger accounting) every tick.
        self.tick_hook = tick_hook

        # Largest number of unassigned passengers seen in the waiting queue, and the tick
        # when it happened. Updated by _track_queue() after each assignment step;
        # returned in SimulationResult and printed under "Observations" by output.py.
        self.peak_queue_length = 0
        self.peak_queue_time = 0

        # Ingest relies on request times never decreasing; check it once up front.
        times = [p.request_time for p in self.pending]
        if any(a > b for a, b in zip(times, times[1:])):
            raise ValueError("passengers must be ordered by non-decreasing request time")

    def run(self) -> SimulationResult:
        """Run ticks until every passenger has arrived.

        Returns:
            A ``SimulationResult`` describing the finished run.

        Raises:
            SimulationGuardError: If the clock reaches ``config.max_ticks`` while
                passengers are still unfinished.
            RuntimeError: If the strategy picks an ineligible elevator.
        """
        while True:
            t = self.time
            # Step 1: new requests whose time has come join the waiting queue.
            self._ingest(t)                                    # 1
            # Step 2: hand queued passengers to elevators, then record the queue peak.
            self._assign(t)                                    # 2
            self._track_queue(t)
            # Steps 3-5 run per elevator, in ID order.
            for elevator in self.elevators:                    # elevators in ID order
                self.completed.extend(elevator.unload(t))      # 3
                elevator.update_direction()                    # 4
                elevator.load(t)                               # 5
            # Step 6: report positions after boarding, before moving.
            if self.position_sink is not None:                 # 6
                self.position_sink(t, [e.floor for e in self.elevators])
            if self.tick_hook is not None:
                self.tick_hook(self)
            # Step 7: stop as soon as nothing is left to do.
            if self.is_finished():                             # 7
                return SimulationResult(
                    end_time=t,
                    completed=self.completed,
                    elevators=self.elevators,
                    peak_queue_length=self.peak_queue_length,
                    peak_queue_time=self.peak_queue_time,
                )
            # Safety guard against endless runs caused by a bug.
            if t >= self.config.max_ticks:                     # safety guard (AMB-28, D-11)
                unfinished = self.unfinished_count()
                raise SimulationGuardError(
                    f"simulation exceeded max ticks ({self.config.max_ticks}) "
                    f"with {unfinished} unfinished passenger(s); "
                    f"raise --max-ticks if the input legitimately needs more time"
                )
            # Step 8: every elevator moves at most one floor.
            for elevator in self.elevators:                    # 8
                elevator.move()
            # Step 9: advance the clock.
            self.time += 1                                     # 9

    # ----- steps ----------------------------------------------------------------
    def _ingest(self, t: int) -> None:
        """Move passengers whose request time is ``t`` from pending to the waiting queue.

        Args:
            t: Current tick.

        Returns:
            None.
        """
        while self.pending and self.pending[0].request_time == t:
            passenger = self.pending.popleft()
            passenger.state = PassengerState.WAITING
            self.waiting.append(passenger)                     # after older waiters: FIFO

    def _assign(self, t: int) -> None:
        """Assign waiting passengers to elevators in strict FIFO order.

        Args:
            t: Current tick, passed to the strategy and stored as assign time.

        Returns:
            None.

        Raises:
            RuntimeError: If the strategy returns an elevator that is not eligible.
        """
        # Eligibility is capacity only and identical for every passenger, so if the queue
        # head cannot be assigned nobody behind it can: stopping keeps strict FIFO.
        while self.waiting:
            # Step 1: elevators that can still reserve a seat.
            eligible = [e for e in self.elevators if e.has_capacity()]
            if not eligible:
                break
            # Step 2: let the strategy pick a car for the queue head.
            passenger = self.waiting[0]
            chosen = self.strategy.select(passenger, eligible, t)
            if chosen not in eligible:
                raise RuntimeError(f"strategy {self.strategy.name} chose an ineligible elevator")
            # Step 3: remove the passenger from the queue and bind it to the car.
            self.waiting.popleft()
            chosen.assign(passenger, t)

    def _track_queue(self, t: int) -> None:
        """Record the largest waiting-queue length and when it first occurred.

        Args:
            t: Current tick.

        Returns:
            None.
        """
        if len(self.waiting) > self.peak_queue_length:
            self.peak_queue_length = len(self.waiting)
            self.peak_queue_time = t

    # ----- state queries --------------------------------------------------------
    def is_finished(self) -> bool:
        """Whether the run is complete.

        Returns:
            True if no passenger is pending or waiting and every elevator is idle.
        """
        return (
            not self.pending
            and not self.waiting
            and all(not e.is_busy() for e in self.elevators)
        )

    def unfinished_count(self) -> int:
        """Count passengers who have not arrived yet.

        Returns:
            Pending + waiting + assigned + onboard passengers.
        """
        in_cars = sum(len(e.assigned) + len(e.onboard) for e in self.elevators)
        return len(self.pending) + len(self.waiting) + in_cars
