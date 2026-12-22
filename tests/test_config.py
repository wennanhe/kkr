import pytest

from elevator_sim.config import DEFAULT_MAX_TICKS, SimulationConfig
from elevator_sim.errors import ConfigError


def make(**overrides):
    values = dict(elevators=3, floors=10, capacity=5, algorithm="NEAREST_CAR")
    values.update(overrides)
    return SimulationConfig(**values)


def test_valid_config_and_defaults():
    config = make()
    assert config.max_ticks == DEFAULT_MAX_TICKS == 10_000
    assert config.algorithm == "NEAREST_CAR"


@pytest.mark.parametrize("name", ["round_robin", " Nearest_Car ", "ZONE_BASED"])
def test_algorithm_is_case_insensitive(name):
    assert make(algorithm=name).algorithm == name.strip().upper()


@pytest.mark.parametrize(
    "overrides",
    [
        {"elevators": 0},
        {"elevators": -1},
        {"floors": 1},
        {"floors": 0},
        {"capacity": 0},
        {"max_ticks": 0},
        {"algorithm": "FASTEST"},
        {"elevators": True},
        {"floors": 2.5},
    ],
)
def test_invalid_values_raise_config_error(overrides):
    with pytest.raises(ConfigError):
        make(**overrides)


def test_large_elevator_count_allowed():
    assert make(elevators=50).elevators == 50  # no hard upper bound (AMB-29)
