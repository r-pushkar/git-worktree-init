"""Terminal output and prompts."""

from __future__ import annotations

import os
import sys

_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")

# Set by the CLI: when True (or stdin isn't a terminal) prompts return their default.
assume_yes = False


class Abort(Exception):
    """A user-facing error: printed without a traceback."""


def _paint(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOR else text


def bold(text: str) -> str:
    return _paint("1", text)


def dim(text: str) -> str:
    return _paint("2", text)


def info(msg: str) -> None:
    print(f"{_paint('36', '==>')} {msg}")


def ok(msg: str) -> None:
    print(f"{_paint('32', '✓')} {msg}")


def warn(msg: str) -> None:
    print(f"{_paint('33', 'warning:')} {msg}", file=sys.stderr)


def error(msg: str) -> None:
    print(f"{_paint('31', 'error:')} {msg}", file=sys.stderr)


def interactive() -> bool:
    return not assume_yes and sys.stdin.isatty()


def ask(prompt: str, default: str = "") -> str:
    """Prompt for a value; returns `default` on empty input or when non-interactive."""
    if not interactive():
        return default
    suffix = f" {dim(f'[{default}]')}" if default else ""
    try:
        reply = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        reply = ""
    return reply or default


def confirm(prompt: str) -> bool:
    return ask(f"{prompt} (Y/n)", "y").lower() in ("y", "yes")
