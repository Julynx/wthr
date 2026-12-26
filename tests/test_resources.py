"""Tests for packaged resources and configuration."""

from wthr.resources import (
    load_config,
    load_help_text,
    load_icons,
    load_weather_code_mapping,
)


def test_config_contains_expected_values():
    config = load_config()
    assert config["forecast_url"].startswith("https://api.open-meteo.com/")
    assert config["geocoding_url"].startswith("https://geocoding-api.open-meteo.com/")
    assert config["update_interval_seconds"] == 3600
    assert config["resize_poll_interval_seconds"] > 0
    assert config["forecast_days"] == 8


def test_icons_have_expected_shape():
    icons = load_icons()
    assert len(icons) == 8
    for name, icon in icons.items():
        assert len(icon) == 13, name
        assert icon[-2] == "        -temp-        ", name
        assert icon[-1] == "        -city-        ", name
        for line in icon:
            assert len(line) == 22, f"{name}: {line!r}"


def test_weather_codes_cover_open_meteo_documented_codes():
    categories, fallback = load_weather_code_mapping()
    documented_codes = {
        0,
        1,
        2,
        3,
        45,
        48,
        51,
        53,
        55,
        56,
        57,
        61,
        63,
        65,
        66,
        67,
        71,
        73,
        75,
        77,
        80,
        81,
        82,
        85,
        86,
        95,
        96,
        99,
    }
    assert documented_codes <= set(categories)
    assert fallback == "clouds"
    icons = load_icons()
    for category in set(categories.values()) | {fallback}:
        if category == "clear":
            assert "clear_day" in icons
            assert "clear_night" in icons
        else:
            assert category in icons


def test_help_text_mentions_open_meteo_and_help_flag():
    help_text = load_help_text()
    assert "Open-Meteo" in help_text
    assert "--help" in help_text
    assert "openweathermap" not in help_text.lower()
    assert "api key" not in help_text.lower()
