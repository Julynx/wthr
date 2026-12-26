"""Open-Meteo API client, domain models, and weather code mapping."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from time import sleep
from typing import Any

import requests


class WeatherServiceError(RuntimeError):
    """Raised when Open-Meteo cannot be reached or returns unusable data."""

    def __init__(self, message: str, debug_payload: Any = None) -> None:
        """Stores the user-facing message and optional API debug payload."""
        super().__init__(message)
        self.debug_payload = debug_payload


class LocationNotFoundError(LookupError):
    """Raised when Open-Meteo geocoding cannot resolve a location."""

    def __init__(self, city_name: str) -> None:
        """Stores the unresolved location name."""
        super().__init__(f"Could not find location of {city_name}.")
        self.city_name = city_name


@dataclass(frozen=True)
class Location:
    """Resolved location returned by Open-Meteo geocoding."""

    name: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class CurrentWeather:
    """Current weather values formatted for display."""

    temperature_text: str
    weather_category: str


@dataclass(frozen=True)
class ForecastDay:
    """One daily forecast entry formatted for display."""

    date_text: str
    weather_category: str
    minimum_temperature_text: str
    maximum_temperature_text: str


@dataclass(frozen=True)
class WeatherReport:
    """Current conditions and daily forecast returned by Open-Meteo."""

    current: CurrentWeather
    forecast: list[ForecastDay]


def format_current_temperature(temperature: float) -> str:
    """Formats the current temperature by truncating the decimal part."""
    return str(temperature).split(".", maxsplit=1)[0]


def format_forecast_temperature(temperature: float) -> str:
    """Formats a daily forecast temperature with the original +1 adjustment."""
    return str(int(temperature) + 1)


class OpenMeteoClient:
    """Client for Open-Meteo forecast and geocoding endpoints."""

    def __init__(
        self,
        config: dict[str, Any],
        weather_code_categories: dict[int, str],
        fallback_category: str,
        session: requests.Session | None = None,
        sleep_function: Callable[[float], None] = sleep,
        logger: logging.Logger | None = None,
    ) -> None:
        """Stores configuration, weather code mapping, and injected services."""
        self.config = config
        self.weather_code_categories = weather_code_categories
        self.fallback_category = fallback_category
        self.session = session or requests.Session()
        self.sleep_function = sleep_function
        self.logger = logger or logging.getLogger(__name__)

    def _debug_payload(self, response: requests.Response) -> Any:
        """Returns the response JSON or text for diagnostic reporting."""
        try:
            return response.json()
        except ValueError:
            return response.text

    def _request_json(
        self,
        url: str,
        parameters: dict[str, Any],
        operation: str,
    ) -> Any:
        """Performs a GET request with timeout, retries, and exponential backoff."""
        max_attempts = int(self.config["max_request_attempts"])
        initial_backoff = float(self.config["initial_backoff_seconds"])
        timeout = float(self.config["request_timeout_seconds"])
        last_error: requests.RequestException | None = None
        last_payload: Any = None

        for attempt_index in range(max_attempts):
            try:
                response = self.session.get(
                    url,
                    params=parameters,
                    headers={"User-Agent": "wthr"},
                    timeout=timeout,
                )
            except requests.RequestException as error:
                last_error = error
                last_payload = None
            else:
                status_code = response.status_code
                retryable_status = status_code == 429 or status_code >= 500
                if not retryable_status:
                    try:
                        response.raise_for_status()
                        return response.json()
                    except requests.RequestException as error:
                        raise WeatherServiceError(
                            f"Failed to {operation}: HTTP {status_code}.",
                            debug_payload=self._debug_payload(response),
                        ) from error
                    except ValueError as error:
                        raise WeatherServiceError(
                            f"Failed to {operation}: response was not valid JSON.",
                            debug_payload=self._debug_payload(response),
                        ) from error

                last_error = requests.HTTPError(
                    f"HTTP {status_code} while trying to {operation}.",
                    response=response,
                )
                last_payload = self._debug_payload(response)

            if attempt_index < max_attempts - 1:
                delay_seconds = initial_backoff * (2**attempt_index)
                self.logger.warning(
                    "Retrying %s in %.2f seconds after error: %s",
                    operation,
                    delay_seconds,
                    last_error,
                )
                self.sleep_function(delay_seconds)

        raise WeatherServiceError(
            f"Failed to {operation} after {max_attempts} attempts: {last_error}",
            debug_payload=last_payload,
        ) from last_error

    def map_weather_code(self, weather_code: int) -> str:
        """Maps an Open-Meteo WMO weather code to an icon category."""
        return self.weather_code_categories.get(weather_code, self.fallback_category)

    def resolve_location(self, city_name: str) -> Location:
        """Resolves a city name through the Open-Meteo geocoding API."""
        data = self._request_json(
            self.config["geocoding_url"],
            {
                "name": city_name,
                "count": 1,
                "language": "en",
                "format": "json",
            },
            f"resolve location '{city_name}'",
        )
        results = data.get("results") if isinstance(data, dict) else None
        if not results:
            raise LocationNotFoundError(city_name)

        try:
            first_result = results[0]
            return Location(
                name=str(first_result["name"]),
                latitude=float(first_result["latitude"]),
                longitude=float(first_result["longitude"]),
            )
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise WeatherServiceError(
                f"Could not parse geocoding response: {error}",
                debug_payload=data,
            ) from error

    def get_weather(self, location: Location) -> WeatherReport:
        """Fetches and parses current conditions and daily forecast data."""
        forecast_days = int(self.config["forecast_days"])
        data = self._request_json(
            self.config["forecast_url"],
            {
                "latitude": location.latitude,
                "longitude": location.longitude,
                "current": "temperature_2m,weather_code",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min",
                "timezone": "auto",
                "forecast_days": forecast_days,
                "temperature_unit": "celsius",
            },
            f"fetch weather for {location.name}",
        )

        try:
            current = data["current"]
            current_weather = CurrentWeather(
                temperature_text=format_current_temperature(current["temperature_2m"]),
                weather_category=self.map_weather_code(int(current["weather_code"])),
            )
            daily = data["daily"]
            dates = daily["time"]
            weather_codes = daily["weather_code"]
            minimums = daily["temperature_2m_min"]
            maximums = daily["temperature_2m_max"]
            if (
                len(dates) < forecast_days
                or len(weather_codes) < forecast_days
                or len(minimums) < forecast_days
                or len(maximums) < forecast_days
            ):
                raise ValueError(
                    f"Open-Meteo returned fewer than {forecast_days} forecast days."
                )
            forecast = [
                ForecastDay(
                    date_text=str(dates[day_index]),
                    weather_category=self.map_weather_code(
                        int(weather_codes[day_index])
                    ),
                    minimum_temperature_text=format_forecast_temperature(
                        minimums[day_index]
                    ),
                    maximum_temperature_text=format_forecast_temperature(
                        maximums[day_index]
                    ),
                )
                for day_index in range(forecast_days)
            ]
        except (KeyError, TypeError, ValueError) as error:
            raise WeatherServiceError(
                f"Could not parse Open-Meteo response: {error}",
                debug_payload=data,
            ) from error

        return WeatherReport(current=current_weather, forecast=forecast)
