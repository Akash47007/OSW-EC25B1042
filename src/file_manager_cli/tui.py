from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .output import COLORS, colorize
from .state import StateStore


@dataclass(frozen=True)
class MenuOption:
    id: str
    title: str
    color: str


MENU_OPTIONS = [
    MenuOption("1", "List contents", COLORS.green),
    MenuOption("2", "Create folders", COLORS.green),
    MenuOption("3", "Create files", COLORS.green),
    MenuOption("4", "Change directory", COLORS.green),
    MenuOption("5", "Delete target", COLORS.yellow),
    MenuOption("6", "Rename target", COLORS.yellow),
    MenuOption("7", "Copy file", COLORS.blue),
    MenuOption("8", "Move target", COLORS.blue),
    MenuOption("9", "Show info", COLORS.blue),
    MenuOption("10", "Search", COLORS.magenta),
    MenuOption("11", "Trash", COLORS.magenta),
    MenuOption("12", "Trash list", COLORS.magenta),
    MenuOption("13", "Restore", COLORS.magenta),
    MenuOption("14", "Copy path", COLORS.cyan),
    MenuOption("15", "Print absolute path", COLORS.cyan),
    MenuOption("16", "Tree view", COLORS.cyan),
    MenuOption("17", "Clear trash", COLORS.yellow),
    MenuOption("18", "Undo last destructive action", COLORS.yellow),
    MenuOption("19", "Bulk multi-select action", COLORS.white),
    MenuOption("20", "Clear screen", COLORS.cyan),
    MenuOption("0", "Exit GUI", COLORS.red),
]


def _format_bytes(value: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(value)
    for unit in units:
        if size < 1024.0 or unit == units[-1]:
            return f"{size:.1f}{unit}"
        size /= 1024.0
    return f"{value}B"


def _status_bar(state_store: StateStore) -> str:
    cwd = state_store.load().cwd
    try:
        item_count = sum(1 for _ in cwd.iterdir())
    except OSError:
        item_count = 0
    try:
        usage = shutil.disk_usage(cwd)
        free_space = _format_bytes(usage.free)
    except OSError:
        free_space = "unknown"
    return f"CWD: {cwd} | Items: {item_count} | Free: {free_space}"


def _render_menu(output_fn: Callable[[str], None], state_store: StateStore, selected: int, use_color: bool) -> None:
    output_fn("\033[2J\033[H")
    output_fn(colorize(f"{COLORS.bold}=== File Explorer Command-Line GUI ==={COLORS.reset}", COLORS.cyan, use_color))
    output_fn(colorize(_status_bar(state_store), COLORS.dim, use_color))
    output_fn(colorize("Use ↑/↓ and Enter, or type option number.", COLORS.dim, use_color))
    output_fn("")

    for index, option in enumerate(MENU_OPTIONS):
        text = f"{option.id}) {option.title}"
        if index == selected:
            highlighted = f"> {text}"
            output_fn(colorize(f"{COLORS.bold}{highlighted}{COLORS.reset}", COLORS.yellow, use_color))
        else:
            output_fn(colorize(f"  {text}", option.color, use_color))


def _read_escape_sequence(read_char: Callable[[int], str]) -> str:
    sequence = ""
    for _ in range(8):
        chunk = read_char(1)
        if not chunk:
            break
        sequence += chunk
        if sequence in {"O", "["}:
            continue
        if sequence.startswith("O") and len(sequence) == 2 and sequence[-1] in {"A", "B", "C", "D"}:
            break
        if chunk.isalpha() or chunk == "~":
            break
    return sequence


def _read_choice(
    input_fn: Callable[[str], str],
    selected: int,
) -> str:
    if not sys.stdin.isatty():
        return input_fn("Choose an option: ").strip()

    try:
        import termios
        import tty

        file_descriptor = sys.stdin.fileno()
        old_settings = termios.tcgetattr(file_descriptor)
        tty.setraw(file_descriptor)
        buffer = ""
        try:
            while True:
                char = sys.stdin.read(1)
                if char in {"\r", "\n"}:
                    if buffer:
                        return buffer
                    return MENU_OPTIONS[selected].id
                if char == "\x03":
                    return "0"
                if char == "\x1b":
                    sequence = _read_escape_sequence(sys.stdin.read)
                    if sequence.endswith("A"):
                        return "__UP__"
                    elif sequence.endswith("B"):
                        return "__DOWN__"
                    continue
                if char.isdigit():
                    buffer += char
                    if len(buffer) > 2:
                        buffer = buffer[-2:]
                elif char in {"\x7f", "\b"}:
                    buffer = buffer[:-1]
        finally:
            termios.tcsetattr(file_descriptor, termios.TCSADRAIN, old_settings)
    except Exception:
        return input_fn("Choose an option: ").strip()


def _run_with_progress(
    label: str,
    commands: list[list[str]],
    command_runner: Callable[..., int],
    state_store: StateStore,
    output_fn: Callable[[str], None],
    input_fn: Callable[[str], str],
    use_color: bool,
) -> None:
    total = len(commands)
    if total == 0:
        return

    for index, cmd in enumerate(commands, start=1):
        bar_size = 20
        filled = int((index / total) * bar_size)
        bar = "#" * filled + "-" * (bar_size - filled)
        output_fn(colorize(f"{label}: [{bar}] {index}/{total}", COLORS.cyan, use_color))
        command_runner(cmd, state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)


def _bulk_action(
    command_runner: Callable[..., int],
    state_store: StateStore,
    output_fn: Callable[[str], None],
    input_fn: Callable[[str], str],
    use_color: bool,
) -> None:
    output_fn(colorize("Bulk actions: delete | trash | copy | move", COLORS.white, use_color))
    try:
        action = input_fn("Action: ").strip().lower()
        items = [item.strip() for item in input_fn("Comma-separated item paths: ").split(",") if item.strip()]
    except (EOFError, KeyboardInterrupt):
        output_fn(colorize("Bulk action cancelled.", COLORS.yellow, use_color))
        return

    if not items:
        output_fn(colorize("No items provided.", COLORS.red, use_color))
        return

    commands: list[list[str]] = []
    if action == "delete":
        commands = [["delete", item, "--yes"] for item in items]
    elif action == "trash":
        commands = [["trash", item] for item in items]
    elif action == "copy":
        destination = input_fn("Destination directory/path: ").strip()
        if destination:
            commands = [["copy", item, destination] for item in items]
    elif action == "move":
        destination = input_fn("Destination directory/path: ").strip()
        if destination:
            commands = [["move", item, destination] for item in items]
    else:
        output_fn(colorize("Unsupported bulk action.", COLORS.red, use_color))
        return

    _run_with_progress(
        label=f"Bulk {action}",
        commands=commands,
        command_runner=command_runner,
        state_store=state_store,
        output_fn=output_fn,
        input_fn=input_fn,
        use_color=use_color,
    )


def _handle_menu_choice(
    choice: str,
    command_runner: Callable[..., int],
    state_store: StateStore,
    output_fn: Callable[[str], None],
    input_fn: Callable[[str], str],
    use_color: bool,
) -> bool:
    if choice == "0":
        output_fn(colorize("Exiting GUI mode.", COLORS.cyan, use_color))
        return False

    if choice == "1":
        command_runner(["list"], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "2":
        names = input_fn("Folder names (space separated, parent,child allowed): ").strip().split()
        if names:
            command_runner(["folders", *names], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "3":
        names = input_fn("File names (space separated): ").strip().split()
        if names:
            command_runner(["files", *names], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "4":
        folder = input_fn("Folder path: ").strip()
        if folder:
            command_runner(["cd", folder], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "5":
        name = input_fn("Target to delete: ").strip()
        if name:
            command_runner(["delete", name], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "6":
        old_name = input_fn("Old name: ").strip()
        new_name = input_fn("New name: ").strip()
        if old_name and new_name:
            command_runner(["rename", old_name, new_name], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "7":
        source = input_fn("Source file: ").strip()
        destination = input_fn("Destination path: ").strip()
        if source and destination:
            command_runner(["copy", source, destination], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "8":
        source = input_fn("Source path: ").strip()
        destination = input_fn("Destination path: ").strip()
        if source and destination:
            command_runner(["move", source, destination], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "9":
        name = input_fn("Target for info: ").strip()
        if name:
            command_runner(["info", name], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "10":
        pattern = input_fn("Search pattern: ").strip()
        if pattern:
            command_runner(["search", pattern], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "11":
        name = input_fn("Target to send to trash: ").strip()
        if name:
            command_runner(["trash", name], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "12":
        command_runner(["trash-list"], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "13":
        item = input_fn("Trash item token: ").strip()
        destination = input_fn("Optional destination (Enter to skip): ").strip()
        if item:
            args = ["restore", item]
            if destination:
                args.append(destination)
            command_runner(args, state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "14":
        name = input_fn("File/folder name: ").strip()
        if name:
            command_runner(["copypath", name], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "15":
        name = input_fn("File/folder name: ").strip()
        if name:
            command_runner(["path", name], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "16":
        target = input_fn("Target path (Enter for current): ").strip() or "."
        depth = input_fn("Depth (Enter for full): ").strip()
        args = ["tree", target]
        if depth:
            args.extend(["--depth", depth])
        command_runner(args, state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "17":
        command_runner(["trash-clear"], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "18":
        command_runner(["undo"], state_store=state_store, output_fn=output_fn, input_fn=input_fn, use_color=use_color)
    elif choice == "19":
        _bulk_action(command_runner, state_store, output_fn, input_fn, use_color)
    elif choice == "20":
        output_fn("\033[2J\033[H")
    else:
        output_fn(colorize("Invalid option. Please choose a valid menu number.", COLORS.red, use_color))

    return True


def start_gui(
    state_store: StateStore,
    command_runner: Callable[..., int],
    output_fn: Callable[[str], None] = print,
    input_fn: Callable[[str], str] = input,
    use_color: bool = True,
) -> int:
    output_fn(colorize("Starting GUI mode...", COLORS.cyan, use_color))

    selected = 0

    running = True
    while running:
        _render_menu(output_fn=output_fn, state_store=state_store, selected=selected, use_color=use_color)
        try:
            choice = _read_choice(
                input_fn=input_fn,
                selected=selected,
            )
        except (EOFError, KeyboardInterrupt):
            output_fn(colorize("\nExiting GUI mode.", COLORS.cyan, use_color))
            return 0

        if choice == "__UP__":
            selected = (selected - 1) % len(MENU_OPTIONS)
            continue
        if choice == "__DOWN__":
            selected = (selected + 1) % len(MENU_OPTIONS)
            continue

        for index, option in enumerate(MENU_OPTIONS):
            if option.id == choice:
                selected = index
                break

        try:
            running = _handle_menu_choice(
                choice=choice,
                command_runner=command_runner,
                state_store=state_store,
                output_fn=output_fn,
                input_fn=input_fn,
                use_color=use_color,
            )
        except (EOFError, KeyboardInterrupt):
            output_fn(colorize("\nAction cancelled.", COLORS.yellow, use_color))
            running = True

        if running and sys.stdin.isatty():
            input_fn("\nPress Enter to continue...")

    return 0
