"""Tests for Open-Meteo API client, retries, parsing, and error handling."""

import logging

import pytest
import requests

from wthr.api import (
    Location,
    LocationNotFoundError,
    OpenMeteoClient,
    WeatherServiceError,
    format_current_temperature,
    format_forecast_temperature,
)


class FakeResponse:
    """Minimal requests.Response stand-in for unit tests."""

    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text

    def json(self):
        if self._json_data is None:
            raise ValueError("No JSON")
        return self._json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(
                f"HTTP {self.status_code}",
                response=self,
            )


class FakeSession:
    """Session stand-in returning queued outcomes."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make_client(config, weather_code_mapping, session=None, sleep_calls=None):
    categories, fallback = weather_code_mapping
    recorded_sleeps = sleep_calls if sleep_calls is not None else []

    def record_sleep(seconds):
        recorded_sleeps.append(seconds)

    return OpenMeteoClient(
        config=config,
        weather_code_categories=categories,
        fallback_category=fallback,
        session=session,
        sleep_function=record_sleep,
        logger=logging.getLogger("wthr.test"),
    )


def sample_weather_payload():
    return {
        "current": {"temperature_2m": 11.9, "weather_code": 1},
        "daily": {
            "time": [
                "2026-12-26",
                "2026-12-27",
                "2026-12-28",
                "2026-12-29",
                "2026-12-30",
                "2026-12-31",
                "2027-01-01",
                "2027-01-02",
            ],
            "weather_code": [0, 3, 45, 51, 61, 71, 95, 99],
            "temperature_2m_min": [0.2, 1.2, 2.2, 3.2, 4.2, 5.2, 6.2, 7.2],
            "temperature_2m_max": [10.2, 11.2, 12.2, 13.2, 14.2, 15.2, 16.2, 17.2],
        },
    }


def test_temperature_formatting():
    assert format_current_temperature(11.9) == "11"
    assert format_current_temperature(-1.3) == "-1"
    assert format_current_temperature(0) == "0"
    assert format_forecast_temperature(11.9) == "12"
    assert format_forecast_temperature(-1.3) == "0"
    assert format_forecast_temperature(10.0) == "11"


def test_map_weather_code_all_categories(config, weather_code_mapping):
    client = make_client(config, weather_code_mapping)
    expected = {
        0: "clear",
        1: "clear",
        2: "clouds",
        3: "clouds",
        45: "fog",
        48: "fog",
        51: "drizzle",
        53: "drizzle",
        55: "drizzle",
        56: "drizzle",
        57: "drizzle",
        61: "rain",
        63: "rain",
        65: "rain",
        66: "rain",
        67: "rain",
        71: "snow",
        73: "snow",
        75: "snow",
        77: "snow",
        80: "rain",
        81: "rain",
        82: "rain",
        85: "snow",
        86: "snow",
        95: "thunderstorm",
        96: "thunderstorm",
        99: "thunderstorm",
    }
    for code, category in expected.items():
        assert client.map_weather_code(code) == category
    assert client.map_weather_code(12345) == "clouds"


def test_resolve_location_success(config, weather_code_mapping):
    payload = {"results": [{"name": "Madrid", "latitude": 40.4, "longitude": -3.7}]}
    session = FakeSession([FakeResponse(200, payload)])
    client = make_client(config, weather_code_mapping, session)
    location = client.resolve_location("Madrid")
    assert location == Location("Madrid", 40.4, -3.7)
    assert session.calls[0][1]["params"]["name"] == "Madrid"


def test_resolve_location_not_found(config, weather_code_mapping):
    session = FakeSession([FakeResponse(200, {})])
    client = make_client(config, weather_code_mapping, session)
    with pytest.raises(
        LocationNotFoundError, match="Could not find location of Atlantis"
    ):
        client.resolve_location("Atlantis")


def test_get_weather_success(config, weather_code_mapping):
    session = FakeSession([FakeResponse(200, sample_weather_payload())])
    client = make_client(config, weather_code_mapping, session)
    report = client.get_weather(Location("Madrid", 40.4, -3.7))
    assert report.current.temperature_text == "11"
    assert report.current.weather_category == "clear"
    assert len(report.forecast) == 8
    assert report.forecast[0].date_text == "2026-12-26"
    assert report.forecast[0].minimum_temperature_text == "1"
    assert report.forecast[0].maximum_temperature_text == "11"
    assert [day.weather_category for day in report.forecast] == [
        "clear",
        "clouds",
        "fog",
        "drizzle",
        "rain",
        "snow",
        "thunderstorm",
        "thunderstorm",
    ]


def test_get_weather_parsing_error_keeps_debug_payload(config, weather_code_mapping):
    payload = {"current": {"temperature_2m": 10}}
    session = FakeSession([FakeResponse(200, payload)])
    client = make_client(config, weather_code_mapping, session)
    with pytest.raises(WeatherServiceError) as error_info:
        client.get_weather(Location("Madrid", 40.4, -3.7))
    assert error_info.value.debug_payload == payload
    assert "Could not parse Open-Meteo response" in str(error_info.value)


def test_retry_then_success_with_backoff(config, weather_code_mapping):
    sleeps = []
    session = FakeSession(
        [
            FakeResponse(503, {"error": "busy"}),
            FakeResponse(200, sample_weather_payload()),
        ]
    )
    client = make_client(config, weather_code_mapping, session, sleeps)
    report = client.get_weather(Location("Madrid", 40.4, -3.7))
    assert report.current.weather_category == "clear"
    assert len(session.calls) == 2
    assert sleeps == [config["initial_backoff_seconds"]]


def test_retry_exhaustion_raises_service_error(config, weather_code_mapping):
    sleeps = []
    session = FakeSession(
        [
            requests.ConnectionError("first"),
            requests.Timeout("second"),
            requests.ConnectionError("third"),
        ]
    )
    client = make_client(config, weather_code_mapping, session, sleeps)
    with pytest.raises(WeatherServiceError, match="after 3 attempts"):
        client.get_weather(Location("Madrid", 40.4, -3.7))
    assert len(session.calls) == 3
    assert sleeps == [
        config["initial_backoff_seconds"],
        config["initial_backoff_seconds"] * 2,
    ]


def test_non_retryable_http_error_raises_immediately(config, weather_code_mapping):
    session = FakeSession([FakeResponse(400, {"reason": "bad request"})])
    client = make_client(config, weather_code_mapping, session)
    with pytest.raises(WeatherServiceError) as error_info:
        client.resolve_location("Bad")
    assert "HTTP 400" in str(error_info.value)
    assert error_info.value.debug_payload == {"reason": "bad request"}
    assert len(session.calls) == 1
