"""Command-line interface and runtime orchestration for wthr."""

import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import time
from time import monotonic, sleep
from typing import Any

from .api import (
    Location,
    LocationNotFoundError,
    OpenMeteoClient,
    WeatherReport,
    WeatherServiceError,
)
from .logging_config import configure_logging, report_error
from .rendering import (
    build_current_screen,
    build_forecast_packages,
    current_local_time,
    render_forecast_screen,
)
from .resources import (
    load_config,
    load_help_text,
    load_icons,
    load_weather_code_mapping,
)
from .terminal import Terminal

EXIT_SUCCESS = 0
EXIT_ERROR = 1
EXIT_USAGE_ERROR = 2
EXIT_INTERRUPTED = 130


class ArgumentParsingError(ValueError):
    """Raised when CLI arguments are invalid."""


@dataclass(frozen=True)
class CliOptions:
    """Parsed command-line options."""

    location_text: str
    mode: str
    verbose: bool
    show_help: bool


def parse_arguments(arguments: Sequence[str]) -> CliOptions:
    """Parses CLI arguments into location text, mode, and flags."""
    mode = "default"
    verbose = False
    show_help = False
    location_words: list[str] = []

    for argument in arguments:
        if argument in ("-h", "--help"):
            show_help = True
        elif argument in ("-d", "--mode=default"):
            mode = "default"
        elif argument in ("-f", "--mode=forecast"):
            mode = "forecast"
        elif argument.startswith("--mode="):
            mode_value = argument.split("=", maxsplit=1)[1]
            if mode_value not in ("default", "forecast"):
                raise ArgumentParsingError(f"Invalid mode: {mode_value}")
            mode = mode_value
        elif argument in ("-v", "--verbose"):
            verbose = True
        elif argument.startswith("-"):
            raise ArgumentParsingError(f"Unknown option: {argument}")
        else:
            location_words.append(argument)

    location_text = " ".join(location_words).strip()
    if not location_text and not show_help:
        show_help = True
    return CliOptions(
        location_text=location_text,
        mode=mode,
        verbose=verbose,
        show_help=show_help,
    )


class WeatherApplication:
    """Coordinates weather fetching, rendering, refresh loops, and resize events."""

    def __init__(
        self,
        config: dict[str, Any],
        icons: dict[str, list[str]],
        client: OpenMeteoClient,
        terminal: Terminal,
        logger: logging.Logger,
        sleep_function: Callable[[float], None] = sleep,
        clock_function: Callable[[], float] = monotonic,
        current_time_provider: Callable[[], time] = current_local_time,
    ) -> None:
        """Stores configuration, services, and display state dependencies."""
        self.config = config
        self.icons = icons
        self.client = client
        self.terminal = terminal
        self.logger = logger
        self.sleep_function = sleep_function
        self.clock_function = clock_function
        self.current_time_provider = current_time_provider

    def _terminal_size(self) -> Any:
        """Returns the current terminal dimensions using configured fallback."""
        fallback = tuple(self.config["terminal_size_fallback"])
        return self.terminal.get_size(fallback)

    def _render_current_screen(
        self,
        location: Location,
        report: WeatherReport,
    ) -> str:
        """Builds a current-weather screen from an existing report."""
        return build_current_screen(
            category=report.current.weather_category,
            temperature_text=report.current.temperature_text,
            city_name=location.name,
            icons=self.icons,
            terminal_size=self._terminal_size(),
            current_time=self.current_time_provider(),
            config=self.config,
        )

    def _render_forecast_screen(self, report: WeatherReport) -> str:
        """Builds a forecast screen from an existing report."""
        packages = build_forecast_packages(
            forecast_days=report.forecast,
            icons=self.icons,
            current_time=self.current_time_provider(),
            config=self.config,
        )
        return render_forecast_screen(packages, self._terminal_size())

    def _wait_for_next_refresh(
        self,
        redraw_callback: Callable[[], None],
    ) -> None:
        """Waits for the refresh interval while polling for terminal resizes."""
        update_interval = float(self.config["update_interval_seconds"])
        poll_interval = float(self.config["resize_poll_interval_seconds"])
        deadline = self.clock_function() + update_interval
        last_terminal_size = self._terminal_size()

        while True:
            remaining_seconds = deadline - self.clock_function()
            if remaining_seconds <= 0:
                return
            self.sleep_function(min(poll_interval, remaining_seconds))
            current_terminal_size = self._terminal_size()
            if current_terminal_size != last_terminal_size:
                self.logger.debug(
                    "Terminal resized from %s to %s.",
                    last_terminal_size,
                    current_terminal_size,
                )
                last_terminal_size = current_terminal_size
                redraw_callback()

    def run(self, location: Location, mode: str) -> int:
        """Runs the selected display mode until interrupted."""
        if mode == "forecast":
            return self._run_forecast(location)
        return self._run_current(location)

    def _run_current(self, location: Location) -> int:
        """Shows current weather, redraws on resize, and refreshes periodically."""
        report = self.client.get_weather(location)
        self.logger.info("Displaying current weather for %s", location.name)

        def redraw_current() -> None:
            """Renders and displays the latest current-weather report."""
            screen = self._render_current_screen(location, report)
            self.terminal.hide_cursor()
            self.terminal.clear()
            self.terminal.write(screen)

        redraw_current()
        try:
            while True:
                self._wait_for_next_refresh(redraw_current)
                report = self.client.get_weather(location)
                redraw_current()
        except KeyboardInterrupt:
            self.terminal.clear()
            self.terminal.show_cursor()
            return EXIT_INTERRUPTED

    def _run_forecast(self, location: Location) -> int:
        """Shows forecast, redraws on resize, and refreshes periodically."""
        report = self.client.get_weather(location)
        self.logger.info("Displaying forecast for %s", location.name)

        def redraw_forecast() -> None:
            """Renders and displays the latest forecast report."""
            screen = self._render_forecast_screen(report)
            self.terminal.clear(reset=True)
            self.terminal.hide_cursor()
            self.terminal.write(screen)

        redraw_forecast()
        try:
            while True:
                self._wait_for_next_refresh(redraw_forecast)
                report = self.client.get_weather(location)
                redraw_forecast()
        except KeyboardInterrupt:
            self.terminal.clear(reset=True)
            self.terminal.show_cursor()
            return EXIT_INTERRUPTED


def main(arguments: Sequence[str] | None = None) -> int:
    """Runs the wthr CLI and returns a meaningful process exit code."""
    cli_arguments = list(sys.argv[1:] if arguments is None else arguments)
    config = load_config()
    verbose_requested = "--verbose" in cli_arguments or "-v" in cli_arguments
    logger, log_path = configure_logging(config, verbose=verbose_requested)

    try:
        options = parse_arguments(cli_arguments)
    except ArgumentParsingError as error:
        logger.error("Invalid arguments: %s", error)
        sys.stderr.write(
            f"\nError: {error}\nRun 'wthr --help' to see valid options.\n\n"
        )
        return EXIT_USAGE_ERROR

    if options.show_help or not options.location_text:
        sys.stdout.write(load_help_text())
        sys.stdout.flush()
        return EXIT_SUCCESS

    if options.verbose:
        logger.debug("Verbose mode enabled.")
        print("Running in debug mode.")

    print("Computing latitude and longitude...")
    print("(This might take a while.)")
    sys.stdout.flush()

    terminal = Terminal()
    weather_code_categories, fallback_category = load_weather_code_mapping()
    icons = load_icons()
    client = OpenMeteoClient(
        config=config,
        weather_code_categories=weather_code_categories,
        fallback_category=fallback_category,
        logger=logger,
    )
    application = WeatherApplication(
        config=config,
        icons=icons,
        client=client,
        terminal=terminal,
        logger=logger,
    )
    location: Location | None = None
    operation_context = f"resolving location '{options.location_text}'"

    try:
        location = client.resolve_location(options.location_text)
        logger.info("Resolved location %s", location)
        operation_context = f"fetching weather for {location.name}"
        return application.run(location, options.mode)
    except LocationNotFoundError as error:
        report_error(
            logger=logger,
            context=operation_context,
            error=error,
            log_path=log_path,
            verbose=options.verbose,
            suggestion="Check the spelling or try a nearby city.",
        )
        return EXIT_ERROR
    except WeatherServiceError as error:
        report_error(
            logger=logger,
            context=operation_context,
            error=error,
            log_path=log_path,
            debug_payload=error.debug_payload,
            verbose=options.verbose,
        )
        return EXIT_ERROR
    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
        return EXIT_INTERRUPTED
    except Exception as error:  # noqa: BLE001
        report_error(
            logger=logger,
            context=operation_context,
            error=error,
            log_path=log_path,
            verbose=options.verbose,
        )
        return EXIT_ERROR
    finally:
        terminal.show_cursor()
