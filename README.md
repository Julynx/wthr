# wthr
*The current weather and temperature right from your terminal.*
<br><br>

<p align="center">  
  <img width="772" src="https://i.imgur.com/S0pD4ji.png">
</p>
<br>

## Installation

> No account or API key is required. Weather and location data come from [Open-Meteo](https://open-meteo.com/).

Install directly from GitHub:

```sh
pip install git+https://github.com/Julynx/wthr.git
```

Or install with `uv`:

```sh
uv tool install git+https://github.com/Julynx/wthr.git
```

Or install from a local clone:

```sh
git clone https://github.com/Julynx/wthr
cd wthr
pip install .
```

Uninstall with `pip uninstall wthr` or `uv tool uninstall wthr`.

The `wthr` command is now available in your terminal.
<br><br>

## Usage

```
  Displays weather information from Open-Meteo.

  Usage:           wthr [LOCATION] [OPTIONS] ...
  Example:         wthr Dubai

  --mode=default   Equivalent to omitting the '--mode' flag,
  -d               shows the current weather for the location.
  --mode=forecast  Displays an 8-day forecast for the location,
  -f               including minimum and maximum temperatures.
  --verbose        Prints debug information whenever an API
  -v               call fails.
  --help           Show this help message.
  -h
```

The current weather refreshes every 60 minutes. Terminal resizes are detected by polling the terminal size every 0.25 seconds, which works on Windows, Linux, and macOS.

Logs and full error tracebacks are written to the platform log directory. The CLI prints the log file path when an error occurs.

## Development

```sh
uv sync
uv run wthr Dubai
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run bandit -r src
uv run pip-audit
```

The integration tests in `tests/test_integration.py` require internet access to reach Open-Meteo.
