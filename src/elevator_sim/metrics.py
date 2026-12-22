"""Passenger time statistics (requirements §7.3, AMB-21)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from .models import Passenger


@dataclass(frozen=True)
class Stat:
    """Minimum, maximum and average of one metric. All None when there is no data."""

    minimum: Optional[int]
    maximum: Optional[int]
    average: Optional[float]

    @property
    def available(self) -> bool:
        """Whether this statistic has data.

        Returns:
            True if at least one value was summarized, otherwise False.
        """
        return self.average is not None


METRICS: Dict[str, Callable[[Passenger], int]] = {
    "Wait time": lambda p: p.wait_time,
    "Travel time": lambda p: p.travel_time,
    "Total time": lambda p: p.total_time,
}


def summarize(completed: List[Passenger]) -> Dict[str, Stat]:
    """Min / max / average per metric. With no passengers every value is None (N/A).

    Args:
        completed: Passengers who have reached their destination.

    Returns:
        A dict mapping each metric name in ``METRICS`` to its ``Stat``.

    Raises:
        AssertionError: If a passenger in ``completed`` lacks pickup or dropoff time.
    """
    summary: Dict[str, Stat] = {}
    for name, getter in METRICS.items():
        # Collect this metric for every completed passenger.
        values = [getter(p) for p in completed]
        if values:
            summary[name] = Stat(min(values), max(values), sum(values) / len(values))
        else:
            # No data: report N/A instead of failing on an empty list.
            summary[name] = Stat(None, None, None)
    return summary
