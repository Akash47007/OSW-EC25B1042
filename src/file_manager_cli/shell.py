from __future__ import annotations

import readline
import shlex
from pathlib import Path
from typing import Callable

from .cli import execute_command
from .fs_ops import FileManagerError
from .state import StateStore


HISTORY_FILE = Path.home() / ".file_manager_app_history"


DEFAULT_ALIASES = {
    "ls": "list",
    "rm": "delete",
    "mv": "move",
    "cp": "copy",
    "q": "exit",
}


def _load_history() -> None:
    try:
        readline.read_history_file(HISTORY_FILE)
    except FileNotFoundError:
        HISTORY_FILE.touch(exist_ok=True)


def _save_history() -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    readline.write_history_file(HISTORY_FILE)


def start_shell(state_store: StateStore, output_fn: Callable[[str], None] = print, use_color: bool = True) -> int:
    aliases = dict(DEFAULT_ALIASES)
    _load_history()
    output_fn("Interactive mode. Type 'help' for commands, 'clear' to clear screen, and 'exit' to quit.")

    while True:
        try:
            line = input("file-explorer> ").strip()
        except EOFError:
            output_fn("")
            break
        except KeyboardInterrupt:
            output_fn("\nUse 'exit' to close the shell")
            continue

        if not line:
            continue

        if line in {"exit", "quit"}:
            break

        if line == "help":
            output_fn("Use required commands (folders, files, list, pwd, cd, back, delete, rename, copy, move, info)")
            output_fn("Navigation tips: cd - and back return to previous directory")
            output_fn("Extras: search, tree, trash, trash-list, trash-clear, restore, undo, copypath, path, history, alias, aliases, clear")
            continue

        if line == "clear":
            output_fn("\033[2J\033[H")
            continue

        if line == "history":
            for index in range(1, readline.get_current_history_length() + 1):
                output_fn(f"{index}: {readline.get_history_item(index)}")
            continue

        try:
            tokens = shlex.split(line)
        except ValueError as error:
            output_fn(f"Input error: {error}")
            continue
        if not tokens:
            continue

        if tokens[0] == "aliases":
            for key, value in sorted(aliases.items()):
                output_fn(f"{key} = {value}")
            continue

        if tokens[0] == "alias":
            if len(tokens) < 3:
                output_fn("Usage: alias <name> <replacement>")
                continue
            aliases[tokens[1]] = " ".join(tokens[2:])
            output_fn(f"Alias set: {tokens[1]} -> {aliases[tokens[1]]}")
            continue

        command = aliases.get(tokens[0], tokens[0])
        expanded_tokens = shlex.split(command) + tokens[1:]
        try:
            execute_command(
                expanded_tokens,
                state_store=state_store,
                output_fn=output_fn,
                use_color=use_color,
                allow_shell=False,
            )
        except (FileManagerError, OSError) as error:
            output_fn(f"Command failed: {error}")
        except Exception as error:
            output_fn(f"Unexpected shell error: {error}")

    _save_history()
    return 0
