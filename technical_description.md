# wthr Technical Description

## Project overview

`wthr` is a terminal weather application powered by Open-Meteo. It displays the current weather with a large Unicode block icon, temperature, and city name, or an 8-day forecast arranged adaptively by terminal width. It requires no account or API key.

## Compilation and execution

Requirements: Python 3.10 or newer.

Install with `uv`:

```sh
uv sync
uv run wthr Dubai
```

Run from the installed package:

```sh
python -m wthr Dubai
wthr Dubai -f
```

Install as a user tool:

```sh
uv tool install .
```

Run tests and quality checks:

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run bandit -r src
uv run pip-audit
```

## Dependencies

Runtime dependencies are declared in `pyproject.toml` and locked in `uv.lock`:

- `colorama`: enables ANSI terminal sequences on Windows.
- `cursor`: hides and restores the terminal cursor on Windows and POSIX.
- `platformdirs`: resolves the platform log directory.
- `requests`: HTTP client for Open-Meteo.

Development dependencies:

- `pytest`: unit and integration tests.
- `ruff`: formatting and linting.
- `bandit`: static security scanning.
- `pip-audit`: dependency vulnerability scanning.

## Project structure

```text
wthr/
├── pyproject.toml
├── uv.lock
├── README.md
├── LICENSE
├── technical_description.md
├── .github/
│   └── ISSUE_TEMPLATE/
│       ├── bug_report.md
│       └── enhancement.md
├── src/
│   └── wthr/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── api.py
│       ├── rendering.py
│       ├── resources.py
│       ├── terminal.py
│       ├── logging_config.py
│       └── assets/
│           ├── config.json
│           ├── help.txt
│           ├── icons.json
│           └── weather_codes.json
└── tests/
    ├── conftest.py
    ├── test_api.py
    ├── test_cli.py
    ├── test_integration.py
    ├── test_logging_terminal.py
    ├── test_rendering.py
    └── test_resources.py
```

## Module reference

### `src/wthr/resources.py`

Loads configuration, help text, icon art, and weather code mappings from packaged assets at runtime using `importlib.resources`.

Important functions:

- `load_config()`: loads `assets/config.json`.
- `load_help_text()`: loads `assets/help.txt`.
- `load_icons()`: loads `assets/icons.json`.
- `load_weather_code_mapping()`: loads `assets/weather_codes.json` and converts numeric code keys to integers.

### `src/wthr/api.py`

Defines domain models, weather code mapping, Open-Meteo requests, retries, and parsing.

Models and exceptions:

- `Location`: resolved city name, latitude, and longitude.
- `CurrentWeather`: formatted current temperature and weather category.
- `ForecastDay`: date, weather category, minimum and maximum temperatures.
- `WeatherReport`: current conditions and 8 daily forecast entries.
- `WeatherServiceError`: API/network/parsing failure with optional debug payload.
- `LocationNotFoundError`: geocoding returned no matching location.

Important functions and methods:

- `format_current_temperature(temperature)`: truncates current temperature to an integer string.
- `format_forecast_temperature(temperature)`: applies the original `int(value) + 1` adjustment.
- `OpenMeteoClient._request_json(...)`: GET request with timeout, retries on connection errors, HTTP 429, and HTTP 5xx, exponential backoff, and debug payload extraction.
- `OpenMeteoClient.map_weather_code(weather_code)`: maps WMO codes to icon categories.
- `OpenMeteoClient.resolve_location(city_name)`: resolves locations through Open-Meteo geocoding.
- `OpenMeteoClient.get_weather(location)`: fetches current conditions and 8-day forecast and validates response shape.

### `src/wthr/rendering.py`

Builds current weather and forecast terminal screens without performing network I/O.

Important functions:

- `current_local_time()`: returns the current local timezone-aware time.
- `is_night_time(current_time, config)`: preserves the original 20:00 to 08:00 night window.
- `icon_lines_for_category(...)`: returns a copy of an icon block, selecting `clear_day` or `clear_night`.
- `boxer(lines, terminal_size)`: vertically and horizontally centers and truncates an icon block.
- `build_current_screen(...)`: injects temperature and city into an icon block and returns the full screen.
- `format_forecast_date(date_text)`: converts ISO dates to `DD/MM/YYYY`.
- `build_forecast_packages(...)`: creates eight forecast blocks with dates, icons, and min/max temperatures.
- `pack_blocks(...)`: places two text blocks side by side.
- `center_lines(...)`: centers lines to terminal width.
- `forecast_header_text(...)`: returns vertically centered heading text.
- `render_forecast_screen(...)`: selects 4, 3, 2, or 1 forecast columns based on terminal width.

### `src/wthr/terminal.py`

Encapsulates terminal behavior. ANSI sequences are used for clearing and resetting; `colorama` enables ANSI support on Windows.

- `Terminal.is_interactive()`: checks whether stdout is a TTY.
- `Terminal.get_size(...)`: returns terminal dimensions with fallback.
- `Terminal.clear(reset=False)`: clears or resets the terminal only when interactive.
- `Terminal.hide_cursor()` / `Terminal.show_cursor()`: cursor visibility for interactive output.
- `Terminal.write(text)`: writes and flushes output.

Non-interactive output does not emit clear sequences or cursor sequences, so piping and redirection remain clean.

### `src/wthr/logging_config.py`

- `get_log_file_path(config, log_directory=None)`: determines the log path via `platformdirs.user_log_dir`.
- `configure_logging(...)`: configures rotating file logging at DEBUG level and console logging at ERROR level.
- `display_error(...)`: prints context, reason, optional verbose debug payload, log file path, and actionable suggestion.
- `report_error(...)`: logs full traceback and calls `display_error`.

### `src/wthr/cli.py`

- `parse_arguments(arguments)`: parses location words, `-d` / `--mode=default`, `-f` / `--mode=forecast`, `-v` / `--verbose`, and `-h` / `--help`.
- `WeatherApplication`: owns display state and runs current or forecast loops.
- `WeatherApplication._wait_for_next_refresh(...)`: waits for the update interval while polling terminal size at `resize_poll_interval_seconds`; calls a redraw callback when size changes.
- `WeatherApplication._run_current(...)`: initial render, resize redraw, and hourly refresh loop.
- `WeatherApplication._run_forecast(...)`: initial forecast render, resize redraw, and hourly refresh loop.
- `main(arguments=None)`: orchestrates configuration, logging, location resolution, error handling, and exit codes.

### `src/wthr/__main__.py`

Allows `python -m wthr` execution.

## Assets and configuration

- `assets/config.json`: URLs, timeouts, retry count, backoff, update interval, resize polling interval, forecast day count, terminal fallback, night boundaries, and logging settings.
- `assets/icons.json`: eight 22-column by 13-row Unicode block weather icons.
- `assets/weather_codes.json`: WMO code to icon category mapping and fallback category.
- `assets/help.txt`: CLI help text.

Changing icons, URLs, update timing, logging limits, or weather code mapping requires editing assets or configuration, not Python logic.

## Weather code mapping

- `0`, `1`: clear
- `2`, `3`: clouds
- `45`, `48`: fog
- `51`, `53`, `55`, `56`, `57`: drizzle
- `61`, `63`, `65`, `66`, `67`, `80`, `81`, `82`: rain
- `71`, `73`, `75`, `77`, `85`, `86`: snow
- `95`, `96`, `99`: thunderstorm
- Unknown codes: clouds fallback

Unreachable icon categories from the old OpenWeatherMap provider were removed.

## Refresh and resize behavior

- Current weather and forecast fetch new data every `update_interval_seconds` (3600 seconds, 60 minutes).
- Both modes poll terminal dimensions every `resize_poll_interval_seconds` (0.25 seconds) using `shutil.get_terminal_size`.
- When dimensions change, the last report is re-rendered for the new dimensions without making another API request.
- This polling workaround works on Windows, where `SIGWINCH` is unavailable, and on POSIX systems.

## Error handling and logging

- Expected network/API/parsing failures raise `WeatherServiceError` with optional debug payload.
- Unknown locations raise `LocationNotFoundError`.
- Both are logged with full traceback to the rotating log file and stderr, then displayed as a friendly actionable error with log file path.
- Unexpected exceptions are caught at the CLI boundary, logged with full traceback, and reported to the user.
- `--verbose` adds the API debug payload to the displayed error.

Exit codes:

- `0`: help or normal exit
- `1`: location/API/runtime failure
- `2`: invalid CLI arguments
- `130`: interrupted by user

## Testing

- `tests/test_resources.py`: asset shape, config values, code coverage, help text.
- `tests/test_api.py`: temperature formatting, weather code mapping, geocoding, parsing, retry/backoff, non-retryable errors.
- `tests/test_rendering.py`: day/night selection, icon copying, boxer layout, forecast packages, all width breakpoints.
- `tests/test_logging_terminal.py`: non-interactive silence, ANSI terminal behavior, file/console traceback logging, friendly errors.
- `tests/test_cli.py`: argument parsing, resize polling, hourly refresh loop behavior, exit codes, error paths.
- `tests/test_integration.py`: live Open-Meteo request and subprocess CLI tests for current weather, forecast, and unknown location.

Integration tests require internet access.

## Preserved behavior

- Current temperature truncation.
- Forecast `+1` temperature adjustment.
- Local-clock clear day/night selection.
- Icon art dimensions, spacing, and forecast layouts.
- Help screen structure.

## Security and hygiene

- No API keys or secrets.
- Location input is passed through URL query parameters by `requests`, avoiding shell injection.
- Runtime and development dependencies are locked in `uv.lock`.
- `ruff`, `bandit`, `pip-audit`, and `pytest` pass.
- Packaging is defined in `pyproject.toml`; wheel data includes all asset files.
