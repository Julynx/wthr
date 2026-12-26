"""Tests for terminal screen rendering and weather icon selection."""

import os
from copy import deepcopy
from datetime import time

from wthr.api import ForecastDay
from wthr.rendering import (
    boxer,
    build_current_screen,
    build_forecast_packages,
    format_forecast_date,
    icon_lines_for_category,
    is_night_time,
    render_forecast_screen,
)


def terminal(columns, lines):
    return os.terminal_size((columns, lines))


def test_is_night_time_boundaries(config):
    assert is_night_time(time(20, 0), config)
    assert is_night_time(time(23, 0), config)
    assert is_night_time(time(0, 0), config)
    assert is_night_time(time(8, 0), config)
    assert not is_night_time(time(8, 1), config)
    assert not is_night_time(time(12, 0), config)
    assert not is_night_time(time(19, 59), config)


def test_icon_lines_for_category_returns_copy(config, icons):
    day_lines = icon_lines_for_category(icons, "clear", time(12, 0), config)
    night_lines = icon_lines_for_category(icons, "clear", time(22, 0), config)
    assert day_lines == icons["clear_day"]
    assert night_lines == icons["clear_night"]
    assert day_lines is not icons["clear_day"]
    day_lines[0] = "changed"
    assert icons["clear_day"][0] != "changed"
    assert (
        icon_lines_for_category(icons, "clouds", time(12, 0), config) == icons["clouds"]
    )


def test_boxer_centers_and_truncates(config, icons):
    lines = list(icons["clouds"])
    for columns, lines_count in [(80, 24), (40, 20), (20, 12)]:
        output = boxer(lines, terminal(columns, lines_count))
        output_lines = output.splitlines()
        rendered_lines = output_lines[-len(lines) :]
        assert len(rendered_lines) == len(lines)
        assert all(len(line) == columns for line in rendered_lines)


def test_build_current_screen(config, icons):
    screen = build_current_screen(
        category="clouds",
        temperature_text="11",
        city_name="Madrid",
        icons=icons,
        terminal_size=terminal(80, 24),
        current_time=time(12, 0),
        config=config,
    )
    assert "11°C" in screen
    assert "Madrid" in screen
    assert "█" in screen


def test_forecast_date_formatting():
    assert format_forecast_date("2026-12-26") == "26/12/2026"
    assert format_forecast_date("2027-01-02") == "02/01/2027"


def forecast_days():
    return [
        ForecastDay("2026-12-26", "clear", "1", "11"),
        ForecastDay("2026-12-27", "clouds", "2", "12"),
        ForecastDay("2026-12-28", "fog", "3", "13"),
        ForecastDay("2026-12-29", "drizzle", "4", "14"),
        ForecastDay("2026-12-30", "rain", "5", "15"),
        ForecastDay("2026-12-31", "snow", "6", "16"),
        ForecastDay("2027-01-01", "thunderstorm", "7", "17"),
        ForecastDay("2027-01-02", "thunderstorm", "8", "18"),
    ]


def test_build_forecast_packages_and_clear_variant(config, icons):
    packages = build_forecast_packages(
        forecast_days=forecast_days(),
        icons=icons,
        current_time=time(22, 0),
        config=config,
    )
    assert len(packages) == 8
    assert [len(package) for package in packages] == [15] * 7 + [14]
    assert packages[0][0].strip() == "26/12/2026"
    assert "| ▼ 1ºC || ▲ 11ºC |" in packages[0][12]
    assert "| ▼ 8ºC || ▲ 18ºC |" in packages[7][12]
    assert [line.strip() for line in packages[0][1:12]] == [
        line.strip() for line in icons["clear_night"][:-2]
    ]


def test_render_forecast_screen_widths(config, icons):
    packages = build_forecast_packages(
        forecast_days=forecast_days(),
        icons=icons,
        current_time=time(12, 0),
        config=config,
    )
    for columns in [120, 112, 111, 90, 82, 81, 60, 52, 51, 30, 22]:
        output = render_forecast_screen(packages, terminal(columns, 40))
        assert "8-DAY FORECAST" in output
        assert "Not enough space!" not in output
        assert "26/12/2026" in output
        assert output.endswith("\n")

    narrow_output = render_forecast_screen(packages, terminal(21, 40))
    assert "Not enough space!" in narrow_output
    assert "8-DAY FORECAST" not in narrow_output
    assert "[Min width: 22]" in narrow_output


def test_config_update_interval_remains_one_hour(config):
    assert deepcopy(config)["update_interval_seconds"] == 3600
