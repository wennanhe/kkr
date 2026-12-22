"""Exception types used by the simulation (system design §10)."""


class ElevatorSimError(Exception):
    """Base class for all expected, user-facing errors.

    Catch this type to handle every error the simulator raises on purpose.
    """


class ConfigError(ElevatorSimError):
    """Invalid startup configuration value (exit code 1).

    Raised by ``SimulationConfig`` when a field has the wrong type, is below its
    minimum, or names an unsupported algorithm.
    """


class InputFileError(ElevatorSimError):
    """Request file cannot be used at all: unreadable, empty, or wrong header (exit code 1).

    Raised by ``load_requests`` for file-level problems. Problems with single rows
    are not errors; those rows are reported as rejected instead.
    """


class SimulationGuardError(ElevatorSimError):
    """The max-tick safety guard fired; indicates a probable routing/scheduling bug (exit code 3).

    Raised by ``Simulation.run`` when the clock reaches ``max_ticks`` while some
    passengers are still unfinished.
    """
