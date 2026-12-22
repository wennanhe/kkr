"""Validated, immutable run configuration (system design §3)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .errors import ConfigError

ALGORITHMS = ("ROUND_ROBIN", "NEAREST_CAR", "ZONE_BASED")
DEFAULT_MAX_TICKS = 10_000
DEFAULT_OUTPUT_DIR = Path("output")


def _require_int(name: str, value: object, minimum: int) -> None:
    """Check that a configuration value is an integer not smaller than ``minimum``.

    Args:
        name: Human-readable field name, used in the error message.
        value: The value to check.
        minimum: The smallest allowed value (inclusive).

    Returns:
        None. The function only validates.

    Raises:
        ConfigError: If ``value`` is not an ``int`` (``bool`` is rejected too) or is
            smaller than ``minimum``.
    """
    # bool is a subclass of int; reject it explicitly.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{name} must be an integer, got {value!r}")
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}")


@dataclass(frozen=True)
class SimulationConfig:
    """Immutable settings for one simulation run, validated on creation.

    Attributes:
        elevators: Number of elevators (>= 1).
        floors: Number of floors N (>= 2). Floors are numbered 1..N.
        capacity: Maximum passengers per elevator (>= 1).
        algorithm: Scheduling algorithm name; normalized to upper case.
        input_path: Path of the request CSV, if any.
        output_dir: Directory where the CSV output files are written.
        max_ticks: Safety limit on simulation time (>= 1).
    """

    elevators: int
    floors: int
    capacity: int
    algorithm: str
    input_path: Optional[Path] = None
    output_dir: Path = DEFAULT_OUTPUT_DIR
    max_ticks: int = DEFAULT_MAX_TICKS

    def __post_init__(self) -> None:
        """Validate every field and normalize the algorithm name.

        Called automatically by the dataclass after ``__init__``.

        Returns:
            None.

        Raises:
            ConfigError: If a numeric field is not an integer or is below its
                minimum, if ``algorithm`` is not a string, or if the algorithm is
                not one of ``ALGORITHMS``.
        """
        # Step 1: numeric fields must be integers within range.
        _require_int("elevator count", self.elevators, 1)
        _require_int("floor count", self.floors, 2)
        _require_int("capacity", self.capacity, 1)
        _require_int("max ticks", self.max_ticks, 1)
        # Step 2: the algorithm must be a string naming a supported strategy.
        if not isinstance(self.algorithm, str):
            raise ConfigError(f"algorithm must be a string, got {self.algorithm!r}")
        normalized = self.algorithm.strip().upper()
        if normalized not in ALGORITHMS:
            raise ConfigError(
                f"unsupported algorithm {self.algorithm!r}; choose one of {', '.join(ALGORITHMS)}"
            )
        # Step 3: store the normalized name (the dataclass is frozen, so bypass __setattr__).
        object.__setattr__(self, "algorithm", normalized)
