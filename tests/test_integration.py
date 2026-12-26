"""Live Open-Meteo and practical CLI integration tests."""

import os
import subprocess
import sys

import pytest

from wthr.api import OpenMeteoClient
from wthr.resources import load_config, load_weather_code_mapping


def build_live_client():
    config = load_config()
    categories, fallback = load_weather_code_mapping()
    return OpenMeteoClient(config, categories, fallback)


def run_cli(arguments, timeout=8, extra_env=None):
    env = os.environ.copy()
    env.update(
        {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
            "COLUMNS": "100",
            "LINES": "36",
        }
    )
    if extra_env:
        env.update(extra_env)

    process = subprocess.Popen(
        [sys.executable, "-m", "wthr", *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.terminate()
        try:
            stdout, stderr = process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
    return timed_out, process.returncode, stdout, stderr


@pytest.mark.integration
def test_live_open_meteo_report():
    client = build_live_client()
    location = client.resolve_location("Madrid")
    assert location.name == "Madrid"
    report = client.get_weather(location)
    assert report.current.temperature_text
    assert len(report.forecast) == 8
    assert all(day.date_text for day in report.forecast)


@pytest.mark.integration
def test_live_cli_current_weather(tmp_path):
    extra_env = {
        "LOCALAPPDATA": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path),
        "HOME": str(tmp_path),
    }
    timed_out, _, stdout, stderr = run_cli(["Madrid"], extra_env=extra_env)
    assert timed_out
    assert "Madrid" in stdout
    assert "°C" in stdout
    assert "█" in stdout
    assert "Traceback" not in stderr


@pytest.mark.integration
def test_live_cli_forecast(tmp_path):
    extra_env = {
        "LOCALAPPDATA": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path),
        "HOME": str(tmp_path),
    }
    timed_out, _, stdout, stderr = run_cli(
        ["Madrid", "-f"],
        extra_env=extra_env,
    )
    assert timed_out
    assert "8-DAY FORECAST" in stdout
    assert "ºC" in stdout
    assert "█" in stdout
    assert "Traceback" not in stderr


@pytest.mark.integration
def test_live_cli_unknown_location(tmp_path):
    extra_env = {
        "LOCALAPPDATA": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path),
        "HOME": str(tmp_path),
    }
    timed_out, return_code, stdout, stderr = run_cli(
        ["NowhereNotACityXYZ"],
        extra_env=extra_env,
    )
    assert not timed_out
    assert return_code == 1
    assert "Could not find location of NowhereNotACityXYZ." in stderr
    assert "Full traceback logged to:" in stderr
