"""Loads wthr configuration, help text, icons, and weather code mappings."""

import json
from functools import lru_cache
from importlib.resources import files
from typing import Any


def _read_asset_text(asset_path: str) -> str:
    """Reads a UTF-8 text asset from the wthr package."""
    return files("wthr").joinpath(asset_path).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    """Loads application configuration from assets/config.json."""
    return json.loads(_read_asset_text("assets/config.json"))


@lru_cache(maxsize=1)
def load_help_text() -> str:
    """Loads the CLI help text from assets/help.txt."""
    return _read_asset_text("assets/help.txt")


@lru_cache(maxsize=1)
def load_icons() -> dict[str, list[str]]:
    """Loads weather icon art from assets/icons.json."""
    return json.loads(_read_asset_text("assets/icons.json"))


@lru_cache(maxsize=1)
def load_weather_code_mapping() -> tuple[dict[int, str], str]:
    """Loads the weather code category mapping and fallback category."""
    data = json.loads(_read_asset_text("assets/weather_codes.json"))
    categories = {int(code): category for code, category in data["categories"].items()}
    return categories, data["fallback_category"]
