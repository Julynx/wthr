"""Cross-platform terminal sizing, clearing, and cursor helpers."""

import shutil
import sys
from typing import TextIO

import colorama
import cursor

CLEAR_SCREEN_SEQUENCE = "\033[2J\033[H"
RESET_TERMINAL_SEQUENCE = "\033c"


class Terminal:
    """Encapsulates interactive terminal behavior for wthr."""

    def __init__(self, stream: TextIO | None = None) -> None:
        """Stores the output stream used for terminal operations."""
        colorama.just_fix_windows_console()
        self.stream = stream or sys.stdout

    def is_interactive(self) -> bool:
        """Returns True when output is attached to an interactive terminal."""
        return bool(getattr(self.stream, "isatty", lambda: False)())

    def get_size(
        self,
        fallback: tuple[int, int],
    ):
        """Returns the terminal size, falling back for non-interactive output."""
        return shutil.get_terminal_size(fallback=fallback)

    def clear(self, reset: bool = False) -> None:
        """Clears the terminal when output is interactive."""
        if not self.is_interactive():
            return
        sequence = RESET_TERMINAL_SEQUENCE if reset else CLEAR_SCREEN_SEQUENCE
        self.write(sequence)

    def hide_cursor(self) -> None:
        """Hides the cursor when output is interactive."""
        if self.is_interactive():
            cursor.hide(stream=self.stream)

    def show_cursor(self) -> None:
        """Restores the cursor when output is interactive."""
        if self.is_interactive():
            cursor.show(stream=self.stream)

    def write(self, text: str) -> None:
        """Writes text to the terminal stream and flushes it."""
        self.stream.write(text)
        self.stream.flush()
