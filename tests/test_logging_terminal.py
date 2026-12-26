"""Tests for terminal behavior and file/console error logging."""

import io
from pathlib import Path

from wthr.logging_config import (
    configure_logging,
    display_error,
    report_error,
)
from wthr.terminal import Terminal


def test_terminal_non_interactive_is_silent(monkeypatch):
    output = io.StringIO()
    monkeypatch.setattr(
        "wthr.terminal.cursor.hide",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("cursor.hide called")),
    )
    monkeypatch.setattr(
        "wthr.terminal.cursor.show",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("cursor.show called")),
    )
    terminal = Terminal(stream=output)
    terminal.clear(reset=True)
    terminal.hide_cursor()
    terminal.show_cursor()
    assert output.getvalue() == ""


def test_terminal_uses_ansi_sequences(monkeypatch):
    class InteractiveStream(io.StringIO):
        def isatty(self):
            return True

    output = InteractiveStream()
    monkeypatch.setattr("wthr.terminal.cursor.hide", lambda **kwargs: None)
    monkeypatch.setattr("wthr.terminal.cursor.show", lambda **kwargs: None)
    terminal = Terminal(stream=output)
    terminal.clear()
    terminal.clear(reset=True)
    assert output.getvalue() == "\033[2J\033[H\033c"


def test_configure_logging_writes_traceback_to_file_and_console(tmp_path):
    config = {
        "log_directory_name": "wthr",
        "log_file_name": "wthr.log",
        "log_max_bytes": 1024 * 1024,
        "log_backup_count": 2,
    }
    console = io.StringIO()
    logger, log_path = configure_logging(
        config,
        log_directory=tmp_path,
        stream=console,
    )
    try:
        raise ValueError("boom")
    except ValueError as error:
        report_error(
            logger=logger,
            context="testing logging",
            error=error,
            log_path=log_path,
            debug_payload={"reason": "boom"},
            verbose=True,
            stream=console,
        )
    file_contents = Path(log_path).read_text(encoding="utf-8")
    console_contents = console.getvalue()
    assert "Traceback (most recent call last)" in file_contents
    assert "ValueError: boom" in file_contents
    assert "Traceback (most recent call last)" in console_contents
    assert "Error while testing logging." in console_contents
    assert "Full traceback logged to:" in console_contents
    assert "Debug information:" in console_contents
    assert '"reason": "boom"' in console_contents


def test_display_error_fallback_message(tmp_path):
    output = io.StringIO()
    log_path = tmp_path / "wthr.log"
    display_error(
        context="testing fallback",
        error=ValueError(),
        log_path=log_path,
        stream=output,
    )
    contents = output.getvalue()
    assert "ValueError" in contents
    assert str(log_path) in contents
    assert "open an issue" in contents.lower()
