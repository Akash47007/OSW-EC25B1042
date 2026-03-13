from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable

from .fs_ops import (
    build_tree_lines,
    describe_last_action,
    FileManagerError,
    change_directory,
    clear_trash,
    copy_file,
    copy_path_to_clipboard,
    delete_target,
    info_target,
    list_contents,
    list_trash,
    make_files,
    make_folders,
    move_target,
    rename_target,
    resolve_path,
    restore_from_trash,
    search_names,
    send_to_trash,
    undo_last_action,
)
from .output import COLORS, colorize
from .state import AppState, StateStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="file-explorer", description="File Explorer Application")
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Start interactive shell mode",
    )
    subparsers = parser.add_subparsers(dest="command")

    folders = subparsers.add_parser("folders", help="Create folders")
    folders.add_argument("names", nargs="+")

    files = subparsers.add_parser("files", help="Create files")
    files.add_argument("names", nargs="+")

    subparsers.add_parser("list", help="List contents")
    subparsers.add_parser("pwd", help="Show current directory")

    cd = subparsers.add_parser("cd", help="Change directory (use '-' for previous)")
    cd.add_argument("folder")

    subparsers.add_parser("back", help="Go back to the previous directory")

    delete = subparsers.add_parser("delete", help="Delete file or folder")
    delete.add_argument("name")
    delete.add_argument("--yes", action="store_true", help="Confirm folder deletion")

    rename = subparsers.add_parser("rename", help="Rename target")
    rename.add_argument("old_name")
    rename.add_argument("new_name")

    copy = subparsers.add_parser("copy", help="Copy file")
    copy.add_argument("source")
    copy.add_argument("destination")

    move = subparsers.add_parser("move", help="Move file or folder")
    move.add_argument("source")
    move.add_argument("destination")

    info = subparsers.add_parser("info", help="Show file details")
    info.add_argument("name")

    search = subparsers.add_parser("search", help="Search by partial name")
    search.add_argument("pattern")

    trash = subparsers.add_parser("trash", help="Send target to trash")
    trash.add_argument("name")

    subparsers.add_parser("trash-list", help="List trash items")
    subparsers.add_parser("trash-clear", help="Remove all items from trash")

    restore = subparsers.add_parser("restore", help="Restore trash item")
    restore.add_argument("item")
    restore.add_argument("destination", nargs="?")

    copypath = subparsers.add_parser("copypath", help="Copy absolute path to clipboard")
    copypath.add_argument("name")

    path_cmd = subparsers.add_parser("path", help="Print absolute path for a file or directory")
    path_cmd.add_argument("name")

    tree_cmd = subparsers.add_parser("tree", help="Show directory tree view")
    tree_cmd.add_argument("target", nargs="?", default=".")
    tree_cmd.add_argument("--depth", type=int, default=None, help="Max tree depth")

    undo_cmd = subparsers.add_parser("undo", help="Undo last destructive action")
    undo_cmd.add_argument("--show", action="store_true", help="Show the pending undo action without applying it")

    subparsers.add_parser("shell", help="Start interactive shell")
    subparsers.add_parser("gui", help="Start colorful command-line GUI mode")
    return parser


def _format_entry(path: Path, use_color: bool) -> str:
    if path.is_dir():
        return colorize(f"[DIR ] {path.name}", COLORS.blue, use_color)
    return colorize(f"[FILE] {path.name}", COLORS.green, use_color)


def _print(message: str, output_fn: Callable[[str], None]) -> None:
    output_fn(message)


def execute_command(
    argv: list[str],
    state_store: StateStore,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    use_color: bool = True,
    allow_shell: bool = True,
) -> int:
    parser = build_parser()
    if not argv:
        parser.print_help()
        return 2

    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        code = error.code if isinstance(error.code, int) else 2
        return code

    if args.interactive:
        if not allow_shell:
            _print("Shell command unavailable in this mode", output_fn)
            return 1
        from .shell import start_shell

        return start_shell(state_store=state_store, output_fn=output_fn, use_color=use_color)

    if args.command is None:
        parser.print_help()
        return 2

    state = state_store.load()
    cwd = state.cwd

    try:
        if args.command == "folders":
            created = make_folders(cwd, args.names)
            _print(f"Created {len(created)} folder(s)", output_fn)

        elif args.command == "files":
            created = make_files(cwd, args.names)
            _print(f"Created {len(created)} file(s)", output_fn)

        elif args.command == "list":
            directories, files = list_contents(cwd)
            for folder in directories:
                _print(_format_entry(folder, use_color), output_fn)
            for file in files:
                _print(_format_entry(file, use_color), output_fn)
            if not directories and not files:
                _print("Directory is empty", output_fn)

        elif args.command == "pwd":
            _print(str(cwd), output_fn)

        elif args.command == "cd":
            if args.folder == "-":
                if not state.previous_cwd:
                    raise FileManagerError("No previous directory found")
                new_cwd = state.previous_cwd
            else:
                new_cwd = change_directory(cwd, args.folder)
            state_store.save(AppState(cwd=new_cwd, previous_cwd=cwd))
            _print(str(new_cwd), output_fn)

        elif args.command == "back":
            if not state.previous_cwd:
                raise FileManagerError("No previous directory found")
            new_cwd = state.previous_cwd
            state_store.save(AppState(cwd=new_cwd, previous_cwd=cwd))
            _print(str(new_cwd), output_fn)

        elif args.command == "delete":
            target = (cwd / args.name).resolve() if not Path(args.name).is_absolute() else Path(args.name).resolve()
            recursive = False
            if target.exists() and target.is_dir():
                if args.yes:
                    recursive = True
                else:
                    choice = input_fn("Delete folder recursively? [y/N]: ").strip().lower()
                    recursive = choice in {"y", "yes"}
                    if not recursive:
                        _print("Cancelled", output_fn)
                        return 1
            deleted = delete_target(cwd, args.name, recursive=recursive)
            _print(f"Deleted: {deleted}", output_fn)

        elif args.command == "rename":
            source, destination = rename_target(cwd, args.old_name, args.new_name)
            _print(f"Renamed: {source.name} -> {destination.name}", output_fn)

        elif args.command == "copy":
            _, destination = copy_file(cwd, args.source, args.destination)
            _print(f"Copied to: {destination}", output_fn)

        elif args.command == "move":
            _, destination = move_target(cwd, args.source, args.destination)
            _print(f"Moved to: {destination}", output_fn)

        elif args.command == "info":
            details = info_target(cwd, args.name)
            _print(f"Path: {details.path}", output_fn)
            _print(f"Type: {'Directory' if details.is_dir else 'File'}", output_fn)
            _print(f"Size: {details.size} bytes", output_fn)
            _print(f"Created: {details.created}", output_fn)
            _print(f"Modified: {details.modified}", output_fn)

        elif args.command == "search":
            matches = search_names(cwd, args.pattern)
            if not matches:
                _print("No matches found", output_fn)
            for item in matches:
                _print(str(item), output_fn)

        elif args.command == "trash":
            token = send_to_trash(cwd, args.name)
            _print(f"Moved to trash as: {token}", output_fn)

        elif args.command == "trash-list":
            items = list_trash()
            if not items:
                _print("Trash is empty", output_fn)
            for key, value in sorted(items.items()):
                _print(f"{key} -> {value}", output_fn)

        elif args.command == "trash-clear":
            removed = clear_trash()
            _print(f"Cleared trash items: {removed}", output_fn)

        elif args.command == "restore":
            restored = restore_from_trash(args.item, args.destination)
            _print(f"Restored: {restored}", output_fn)

        elif args.command == "copypath":
            try:
                target = copy_path_to_clipboard(cwd, args.name)
                _print(f"Copied path: {target}", output_fn)
            except FileManagerError as error:
                if "No clipboard utility found" not in str(error):
                    raise
                target = resolve_path(cwd, args.name)
                if not target.exists():
                    raise FileManagerError(f"Target does not exist: {args.name}")
                _print(f"Clipboard utility not found. Copy this path manually: {target}", output_fn)

        elif args.command == "path":
            target = resolve_path(cwd, args.name)
            if not target.exists():
                raise FileManagerError(f"Target does not exist: {args.name}")
            _print(str(target), output_fn)

        elif args.command == "tree":
            if args.depth is not None and args.depth < 1:
                raise FileManagerError("Depth must be >= 1")
            lines = build_tree_lines(cwd, target_name=args.target, depth=args.depth)
            for line in lines:
                _print(line, output_fn)

        elif args.command == "undo":
            if args.show:
                message = describe_last_action()
            else:
                message = undo_last_action()
            _print(message, output_fn)

        elif args.command == "shell":
            if not allow_shell:
                _print("Shell command unavailable in this mode", output_fn)
                return 1
            from .shell import start_shell

            return start_shell(state_store=state_store, output_fn=output_fn, use_color=use_color)

        elif args.command == "gui":
            if not allow_shell:
                _print("GUI mode unavailable in this context", output_fn)
                return 1
            from .tui import start_gui

            return start_gui(
                state_store=state_store,
                command_runner=execute_command,
                output_fn=output_fn,
                input_fn=input_fn,
                use_color=use_color,
            )

        else:
            parser.print_help()
            return 2

        return 0

    except FileManagerError as error:
        _print(colorize(f"Error: {error}", COLORS.red, use_color), output_fn)
        return 1
    except PermissionError as error:
        _print(colorize(f"Permission denied: {error}", COLORS.red, use_color), output_fn)
        return 1
    except OSError as error:
        _print(colorize(f"I/O error: {error}", COLORS.red, use_color), output_fn)
        return 1
    except Exception as error:
        _print(colorize(f"Unexpected error: {error}", COLORS.red, use_color), output_fn)
        return 1


def main(argv: list[str] | None = None) -> int:
    state_store = StateStore()
    effective_argv = sys.argv[1:] if argv is None else argv
    return execute_command(effective_argv, state_store=state_store)
