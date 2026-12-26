"""Builds current weather and 8-day forecast terminal screens."""

import os
from datetime import datetime, time, timezone
from typing import Any

from .api import ForecastDay

ICON_WIDTH = 22
FORECAST_COLUMN_SEPARATOR = "        "


def current_local_time() -> time:
    """Returns the current local time as a timezone-aware time object."""
    return datetime.now(timezone.utc).astimezone().time()


def is_night_time(current_time: time, config: dict[str, Any]) -> bool:
    """Returns True when the original night-time window is active."""
    night_start = time(hour=int(config["night_start_hour"]))
    night_end = time(hour=int(config["night_end_hour"]))
    return current_time >= night_start or current_time <= night_end


def icon_lines_for_category(
    icons: dict[str, list[str]],
    category: str,
    current_time: time,
    config: dict[str, Any],
) -> list[str]:
    """Returns a copy of the icon lines for a weather category."""
    icon_key = category
    if category == "clear":
        icon_key = "clear_night" if is_night_time(current_time, config) else "clear_day"
    if icon_key not in icons:
        raise KeyError(f"Unknown weather icon category: {category}")
    return list(icons[icon_key])


def boxer(
    lines: list[str],
    terminal_size: os.terminal_size,
) -> str:
    """Centers and truncates current weather lines for the terminal."""
    width = terminal_size.columns
    height = terminal_size.lines
    vertical_padding = int((height / 2) - ((len(lines) - 2) / 2))
    output = "\n" * vertical_padding

    for line in lines:
        if len(line) > width - 3:
            line = line[: width - 3] + "..."
        output += line.center(width) + "\n"

    return output


def build_current_screen(
    category: str,
    temperature_text: str,
    city_name: str,
    icons: dict[str, list[str]],
    terminal_size: os.terminal_size,
    current_time: time,
    config: dict[str, Any],
) -> str:
    """Builds the complete current weather terminal screen."""
    lines = icon_lines_for_category(icons, category, current_time, config)
    lines[-2] = f"{temperature_text}°C"
    lines[-1] = f"{city_name}"
    return boxer(lines, terminal_size)


def format_forecast_date(date_text: str) -> str:
    """Converts an ISO date from Open-Meteo to DD/MM/YYYY."""
    return "/".join(date_text.split("-")[::-1])


def build_forecast_packages(
    forecast_days: list[ForecastDay],
    icons: dict[str, list[str]],
    current_time: time,
    config: dict[str, Any],
) -> list[list[str]]:
    """Builds 8-day forecast text blocks with icons and temperatures."""
    packages: list[list[str]] = []
    last_index = len(forecast_days) - 1

    for day_index, forecast_day in enumerate(forecast_days):
        package = [format_forecast_date(forecast_day.date_text).center(ICON_WIDTH)]
        icon_lines = icon_lines_for_category(
            icons,
            forecast_day.weather_category,
            current_time,
            config,
        )[:-2]
        package.extend(line.center(ICON_WIDTH) for line in icon_lines)
        package.append(
            (
                f"| ▼ {forecast_day.minimum_temperature_text}ºC "
                f"|| ▲ {forecast_day.maximum_temperature_text}ºC |"
            ).center(ICON_WIDTH)
        )
        package.append("")
        if day_index != last_index:
            package.append("")
        packages.append(package)

    return packages


def pack_blocks(first_block: list[str], second_block: list[str]) -> list[str]:
    """Places two text blocks side by side."""
    return [
        first_text + FORECAST_COLUMN_SEPARATOR + second_text
        for first_text, second_text in zip(first_block, second_block, strict=False)
    ]


def center_lines(
    lines: list[str],
    terminal_size: os.terminal_size,
) -> str:
    """Returns lines centered to the terminal width."""
    return "".join(line.center(terminal_size.columns) + "\n" for line in lines)


def forecast_header_text(
    terminal_size: os.terminal_size,
    content_height: int,
) -> str:
    """Returns the vertically centered forecast heading text."""
    vertical_padding = int((terminal_size.lines - content_height) / 2)
    return (
        "\n" * vertical_padding
        + "\n"
        + "8-DAY FORECAST".center(terminal_size.columns)
        + "\n\n"
    )


def render_forecast_screen(
    packages: list[list[str]],
    terminal_size: os.terminal_size,
) -> str:
    """Renders the 8-day forecast adaptively based on terminal width."""
    pair_one = pack_blocks(packages[0], packages[1])
    pair_two = pack_blocks(packages[2], packages[3])
    pair_three = pack_blocks(packages[4], packages[5])
    pair_four = pack_blocks(packages[6], packages[7])

    if terminal_size.columns >= 112:
        return (
            forecast_header_text(terminal_size, 2 * len(pair_one) + 2)
            + center_lines(pack_blocks(pair_one, pair_two), terminal_size)
            + "\n"
            + center_lines(
                pack_blocks(pair_three, pair_four)[:-1],
                terminal_size,
            )
        )
    if terminal_size.columns >= 82:
        return (
            forecast_header_text(terminal_size, 3 * len(pair_one) + 1)
            + center_lines(
                pack_blocks(
                    pack_blocks(packages[0], packages[1]),
                    packages[2],
                ),
                terminal_size,
            )
            + center_lines(
                pack_blocks(
                    pack_blocks(packages[3], packages[4]),
                    packages[5],
                ),
                terminal_size,
            )
            + center_lines(
                pack_blocks(packages[6], packages[7])[:-1],
                terminal_size,
            )
        )
    if terminal_size.columns >= 52:
        return (
            forecast_header_text(terminal_size, 4 * len(pair_one) + 1)
            + center_lines(pair_one, terminal_size)
            + center_lines(pair_two, terminal_size)
            + center_lines(pair_three, terminal_size)
            + center_lines(pair_four[:-1], terminal_size)
        )
    if terminal_size.columns >= 22:
        body = "".join(
            center_lines(
                packages[day_index] if day_index != 7 else packages[day_index][:-1],
                terminal_size,
            )
            for day_index in range(8)
        )
        return forecast_header_text(terminal_size, 8 * len(pair_one) + 1) + body

    vertical_padding = int((terminal_size.lines - 3) / 2)
    return "\n" * vertical_padding + center_lines(
        ["Not enough space!", "", "[Min width: 22]"],
        terminal_size,
    )
