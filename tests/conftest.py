"""Shared pytest fixtures for wthr tests."""

from copy import deepcopy
from typing import Any

import pytest

from wthr.resources import load_config, load_icons, load_weather_code_mapping


@pytest.fixture
def config() -> dict[str, Any]:
    """Returns a mutable copy of the application configuration."""
    return deepcopy(load_config())


@pytest.fixture
def icons() -> dict[str, list[str]]:
    """Returns the application icon set."""
    return load_icons()


@pytest.fixture
def weather_code_mapping() -> tuple[dict[int, str], str]:
    """Returns the weather code category mapping and fallback."""
    return load_weather_code_mapping()
