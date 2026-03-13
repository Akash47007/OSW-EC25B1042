from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Colors:
    reset: str = "\033[0m"
    bold: str = "\033[1m"
    dim: str = "\033[2m"
    blue: str = "\033[94m"
    green: str = "\033[92m"
    yellow: str = "\033[93m"
    red: str = "\033[91m"
    cyan: str = "\033[96m"
    magenta: str = "\033[95m"
    white: str = "\033[97m"


COLORS = Colors()


def colorize(text: str, color: str, enabled: bool = True) -> str:
    if not enabled:
        return text
    return f"{color}{text}{COLORS.reset}"
