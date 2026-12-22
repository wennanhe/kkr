"""Scheduling strategies and the factory that builds the configured one."""

from __future__ import annotations

from ..config import SimulationConfig
from .base import SchedulingStrategy
from .nearest_car import NearestCarStrategy, estimate_pickup_cost
from .round_robin import RoundRobinStrategy
from .zone_based import ZoneBasedStrategy, compute_zones

_STRATEGIES = {
    "ROUND_ROBIN": RoundRobinStrategy,
    "NEAREST_CAR": NearestCarStrategy,
    "ZONE_BASED": ZoneBasedStrategy,
}


def create_strategy(config: SimulationConfig) -> SchedulingStrategy:
    """Build the scheduling strategy named by ``config.algorithm``.

    Args:
        config: Validated configuration; its algorithm name is already upper case.

    Returns:
        A new strategy instance for this run.

    Raises:
        KeyError: If the algorithm name is unknown (cannot happen for a validated config).
    """
    return _STRATEGIES[config.algorithm](config)


__all__ = [
    "SchedulingStrategy",
    "RoundRobinStrategy",
    "NearestCarStrategy",
    "ZoneBasedStrategy",
    "create_strategy",
    "estimate_pickup_cost",
    "compute_zones",
]
