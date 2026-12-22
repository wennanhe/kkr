"""Shared helpers for building and running simulations in memory."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

import pytest

from elevator_sim.config import SimulationConfig
from elevator_sim.models import Passenger
from elevator_sim.simulation import Simulation, SimulationResult

Row = Tuple[int, str, int, int]  # (time, id, source, dest)


def make_passengers(rows: Sequence[Row]) -> List[Passenger]:
    return [
        Passenger(pid, t, source, dest, input_line=index + 2)
        for index, (t, pid, source, dest) in enumerate(rows)
    ]


@dataclass
class Run:
    result: SimulationResult
    log: List[Tuple[int, List[int]]] = field(default_factory=list)

    @property
    def by_id(self) -> Dict[str, Passenger]:
        return {p.id: p for p in self.result.completed}


def run_sim(
    rows: Sequence[Row],
    elevators: int = 1,
    floors: int = 20,
    capacity: int = 4,
    algorithm: str = "NEAREST_CAR",
    max_ticks: int = 10_000,
    tick_hook=None,
) -> Run:
    config = SimulationConfig(
        elevators=elevators, floors=floors, capacity=capacity,
        algorithm=algorithm, max_ticks=max_ticks,
    )
    log: List[Tuple[int, List[int]]] = []
    sim = Simulation(
        config, make_passengers(rows),
        position_sink=lambda t, floors_: log.append((t, list(floors_))),
        tick_hook=tick_hook,
    )
    return Run(sim.run(), log)


@pytest.fixture
def run():
    return run_sim
