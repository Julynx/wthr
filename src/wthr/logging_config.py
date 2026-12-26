"""Logging setup and user-facing error reporting for wthr."""

import json
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, TextIO

from platformdirs import user_log_dir

ISSUE_URL = "https://github.com/Julynx/wthr/issues"


def get_log_file_path(
    config: dict[str, Any],
    log_directory: str | Path | None = None,
) -> Path:
    """Returns the log file path and creates its parent directory."""
    if log_directory is None:
        base_directory = Path(user_log_dir(config["log_directory_name"]))
    else:
        base_directory = Path(log_directory)
    base_directory.mkdir(parents=True, exist_ok=True)
    return base_directory / config["log_file_name"]


def configure_logging(
    config: dict[str, Any],
    verbose: bool = False,
    log_directory: str | Path | None = None,
    stream: TextIO | None = None,
) -> tuple[logging.Logger, Path]:
    """Configures rotating file logging and console error logging."""
    logger = logging.getLogger("wthr")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for existing_handler in list(logger.handlers):
        logger.removeHandler(existing_handler)
        existing_handler.close()

    log_path = get_log_file_path(config, log_directory)
    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=int(config["log_max_bytes"]),
        backupCount=int(config["log_backup_count"]),
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )

    console_handler = logging.StreamHandler(stream or sys.stderr)
    console_handler.setLevel(logging.ERROR)
    console_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    if verbose:
        logger.debug("Verbose logging enabled. Log file: %s", log_path)
    return logger, log_path


def display_error(
    context: str,
    error: BaseException,
    log_path: Path,
    debug_payload: Any = None,
    verbose: bool = False,
    suggestion: str | None = None,
    stream: TextIO | None = None,
) -> None:
    """Displays a friendly, actionable CLI error message."""
    output_stream = stream or sys.stderr
    error_message = str(error) or error.__class__.__name__
    default_suggestion = (
        "Try again later, check your internet connection, or open an issue at "
        f"{ISSUE_URL} with the log file attached."
    )
    output_stream.write(f"\nError while {context}.\n")
    output_stream.write(f"Reason: {error_message}\n")
    if verbose and debug_payload is not None:
        output_stream.write("Debug information:\n")
        if isinstance(debug_payload, (dict, list)):
            output_stream.write(
                json.dumps(debug_payload, indent=4, sort_keys=True) + "\n"
            )
        else:
            output_stream.write(str(debug_payload) + "\n")
    output_stream.write(f"Full traceback logged to: {log_path}\n")
    output_stream.write((suggestion or default_suggestion) + "\n\n")
    output_stream.flush()


def report_error(
    logger: logging.Logger,
    context: str,
    error: BaseException,
    log_path: Path,
    debug_payload: Any = None,
    verbose: bool = False,
    suggestion: str | None = None,
    stream: TextIO | None = None,
) -> None:
    """Logs an exception with traceback and displays a friendly error."""
    logger.error(
        "%s: %s",
        context,
        error,
        exc_info=(type(error), error, error.__traceback__),
    )
    display_error(
        context=context,
        error=error,
        log_path=log_path,
        debug_payload=debug_payload,
        verbose=verbose,
        suggestion=suggestion,
        stream=stream,
    )
