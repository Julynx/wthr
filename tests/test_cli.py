"""Tests for CLI parsing, runtime loops, resize polling, and exit codes."""

import logging
from copy import deepcopy
from datetime import time
from types import SimpleNamespace

import pytest

from wthr.api import (
    CurrentWeather,
    ForecastDay,
    Location,
    LocationNotFoundError,
    WeatherReport,
    WeatherServiceError,
)
from wthr.cli import (
    EXIT_ERROR,
    EXIT_INTERRUPTED,
    EXIT_SUCCESS,
    EXIT_USAGE_ERROR,
    ArgumentParsingError,
    WeatherApplication,
    main,
    parse_arguments,
)
from wthr.resources import load_icons


def sample_report():
    current = CurrentWeather(temperature_text="11", weather_category="clear")
    forecast = [
        ForecastDay(
            date_text=f"2026-12-{26 + day_index}",
            weather_category="clouds",
            minimum_temperature_text=str(day_index + 1),
            maximum_temperature_text=str(day_index + 11),
        )
        for day_index in range(2)
    ] + [
        ForecastDay(
            date_text=f"2027-01-0{day_index + 1}",
            weather_category="clouds",
            minimum_temperature_text=str(day_index + 3),
            maximum_temperature_text=str(day_index + 13),
        )
        for day_index in range(6)
    ]
    return WeatherReport(current=current, forecast=forecast)


def test_parse_arguments():
    cases = [
        ([], ("", "default", False, True)),
        (["Dubai"], ("Dubai", "default", False, False)),
        (["New", "York"], ("New York", "default", False, False)),
        (["New", "York", "-f"], ("New York", "forecast", False, False)),
        (["--mode=forecast", "Madrid"], ("Madrid", "forecast", False, False)),
        (["Madrid", "-d"], ("Madrid", "default", False, False)),
        (["Madrid", "--mode=default"], ("Madrid", "default", False, False)),
        (["Madrid", "-v"], ("Madrid", "default", True, False)),
        (["Madrid", "--verbose"], ("Madrid", "default", True, False)),
        (["-h"], ("", "default", False, True)),
        (["--help", "Madrid"], ("Madrid", "default", False, True)),
    ]
    for arguments, expected in cases:
        options = parse_arguments(arguments)
        assert (
            options.location_text,
            options.mode,
            options.verbose,
            options.show_help,
        ) == expected


def test_parse_arguments_rejects_unknown_option_and_bad_mode():
    with pytest.raises(ArgumentParsingError, match="Unknown option"):
        parse_arguments(["--bad", "Madrid"])
    with pytest.raises(ArgumentParsingError, match="Invalid mode"):
        parse_arguments(["--mode=hourly", "Madrid"])


class FakeTerminal:
    def __init__(self, sizes=None):
        self.sizes = list(sizes or [(80, 24)])
        self.size_index = 0
        self.writes = []
        self.clear_calls = []
        self.hide_calls = 0
        self.show_calls = 0

    def get_size(self, fallback):
        size = self.sizes[min(self.size_index, len(self.sizes) - 1)]
        return SimpleNamespace(columns=size[0], lines=size[1])

    def clear(self, reset=False):
        self.clear_calls.append(reset)

    def hide_cursor(self):
        self.hide_calls += 1

    def show_cursor(self):
        self.show_calls += 1

    def write(self, text):
        self.writes.append(text)


class FakeClient:
    def __init__(self, reports=None):
        self.reports = list(reports or [sample_report()])
        self.calls = 0

    def get_weather(self, location):
        self.calls += 1
        report = self.reports[min(self.calls - 1, len(self.reports) - 1)]
        return report


def make_app(
    config,
    client=None,
    terminal=None,
    sleep_function=None,
    clock_function=None,
    logger=None,
):
    config = deepcopy(config)
    return WeatherApplication(
        config=config,
        icons=load_icons(),
        client=client,
        terminal=terminal or FakeTerminal(),
        logger=logger or logging.getLogger("wthr.test"),
        sleep_function=sleep_function or (lambda seconds: None),
        clock_function=clock_function or (lambda: 0.0),
        current_time_provider=lambda: time(12, 0),
    )


def test_resize_polling_redraws_once_and_respects_update_interval(config):
    terminal = FakeTerminal(sizes=[(80, 24), (80, 24), (100, 30)])
    clock = {"now": 0.0}

    def fake_sleep(seconds):
        clock["now"] += seconds
        if terminal.size_index < len(terminal.sizes) - 1:
            terminal.size_index += 1

    app = make_app(
        config,
        terminal=terminal,
        sleep_function=fake_sleep,
        clock_function=lambda: clock["now"],
    )
    status = app._wait_for_next_refresh(lambda: terminal.writes.append("resize"))
    assert status is None
    assert clock["now"] == pytest.approx(3600)
    assert terminal.writes == ["resize"]


def test_current_loop_refreshes_and_redraws_on_resize(config):
    terminal = FakeTerminal(sizes=[(80, 24), (100, 30), (100, 30)])
    client = FakeClient([sample_report(), sample_report()])
    clock = {"now": 0.0, "slept": 0}

    def fake_sleep(seconds):
        clock["now"] += seconds
        clock["slept"] += 1
        if clock["slept"] == 1:
            terminal.size_index = 1
        if clock["now"] >= 1.5:
            raise KeyboardInterrupt

    app = make_app(
        config,
        client=client,
        terminal=terminal,
        sleep_function=fake_sleep,
        clock_function=lambda: clock["now"],
    )
    app.config["update_interval_seconds"] = 1
    app.config["resize_poll_interval_seconds"] = 0.5
    status = app._run_current(Location("Madrid", 40.4, -3.7))
    assert status == EXIT_INTERRUPTED
    assert client.calls == 2
    assert len(terminal.writes) >= 3
    assert terminal.show_calls == 1


def test_forecast_loop_refreshes(monkeypatch, config):
    terminal = FakeTerminal()
    client = FakeClient([sample_report()])
    clock = {"now": 0.0}

    def fake_sleep(seconds):
        clock["now"] += seconds
        raise KeyboardInterrupt

    app = make_app(
        config,
        client=client,
        terminal=terminal,
        sleep_function=fake_sleep,
        clock_function=lambda: clock["now"],
    )
    app.config["update_interval_seconds"] = 1
    status = app._run_forecast(Location("Madrid", 40.4, -3.7))
    assert status == EXIT_INTERRUPTED
    assert client.calls == 1
    assert terminal.clear_calls[0] is True


def test_main_help_returns_success(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("wthr.logging_config.user_log_dir", lambda name: str(tmp_path))
    status = main(["--help"])
    captured = capsys.readouterr()
    assert status == EXIT_SUCCESS
    assert "Open-Meteo" in captured.out
    assert "--help" in captured.out


def test_main_invalid_option_returns_usage_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("wthr.logging_config.user_log_dir", lambda name: str(tmp_path))
    status = main(["--bad", "Madrid"])
    captured = capsys.readouterr()
    assert status == EXIT_USAGE_ERROR
    assert "Unknown option" in captured.err


def test_main_location_not_found_logs_and_returns_error(
    monkeypatch,
    tmp_path,
    capsys,
):
    monkeypatch.setattr("wthr.logging_config.user_log_dir", lambda name: str(tmp_path))

    def raise_not_found(self, city_name):
        raise LocationNotFoundError(city_name)

    monkeypatch.setattr("wthr.cli.OpenMeteoClient.resolve_location", raise_not_found)
    status = main(["Nowhere"])
    captured = capsys.readouterr()
    log_text = (tmp_path / "wthr.log").read_text(encoding="utf-8")
    assert status == EXIT_ERROR
    assert "Could not find location of Nowhere." in captured.err
    assert "Full traceback logged to:" in captured.err
    assert "Traceback (most recent call last)" in log_text
    assert "LocationNotFoundError" in log_text


def test_main_api_error_shows_debug_payload_when_verbose(
    monkeypatch,
    tmp_path,
    capsys,
):
    monkeypatch.setattr("wthr.logging_config.user_log_dir", lambda name: str(tmp_path))
    monkeypatch.setattr(
        "wthr.cli.OpenMeteoClient.resolve_location",
        lambda self, city_name: Location(city_name, 1.0, 2.0),
    )

    def raise_service_error(self, location):
        raise WeatherServiceError("service down", debug_payload={"reason": "busy"})

    monkeypatch.setattr("wthr.cli.OpenMeteoClient.get_weather", raise_service_error)
    status = main(["Madrid", "--verbose"])
    captured = capsys.readouterr()
    log_text = (tmp_path / "wthr.log").read_text(encoding="utf-8")
    assert status == EXIT_ERROR
    assert "service down" in captured.err
    assert "Debug information:" in captured.err
    assert '"reason": "busy"' in captured.err
    assert "Full traceback logged to:" in captured.err
    assert "Traceback (most recent call last)" in log_text


def test_main_unexpected_error_returns_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("wthr.logging_config.user_log_dir", lambda name: str(tmp_path))

    def raise_unexpected(self, city_name):
        raise RuntimeError("boom")

    monkeypatch.setattr("wthr.cli.OpenMeteoClient.resolve_location", raise_unexpected)
    status = main(["Madrid"])
    captured = capsys.readouterr()
    assert status == EXIT_ERROR
    assert "Traceback (most recent call last)" in captured.err
    assert "Error while resolving location 'Madrid'." in captured.err
