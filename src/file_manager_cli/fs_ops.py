from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4


TRASH_DIR = Path.home() / ".file_manager_app_trash"
TRASH_INDEX = TRASH_DIR / "index.json"
UNDO_DIR = Path.home() / ".file_manager_app_undo"
UNDO_STATE = UNDO_DIR / "last_action.json"


@dataclass
class FileInfo:
    path: Path
    size: int
    created: str
    modified: str
    is_dir: bool


class FileManagerError(Exception):
    pass


def _wrap_os_error(action: str, error: OSError) -> FileManagerError:
    return FileManagerError(f"{action}: {error}")


def _is_critical_path(path: Path) -> bool:
    resolved = path.resolve()
    critical = {
        Path("/").resolve(),
        Path.home().resolve(),
    }
    return resolved in critical


def _ensure_not_critical_path(path: Path, action: str) -> None:
    if _is_critical_path(path):
        raise FileManagerError(f"Refusing to {action} critical path: {path}")


def _atomic_write_json(path: Path, payload: dict[str, str]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_path.replace(path)
    except OSError as error:
        raise _wrap_os_error(f"Failed to write metadata file: {path}", error) from error


def _cleanup_action_artifacts(action: dict[str, str] | None) -> None:
    if not action:
        return
    if action.get("type") == "delete":
        backup = Path(action.get("backup", "")).expanduser()
        if backup.exists() and backup.parent == UNDO_DIR:
            try:
                if backup.is_dir():
                    shutil.rmtree(backup)
                else:
                    backup.unlink()
            except OSError:
                return


def _action_token(name: str) -> str:
    return f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid4().hex[:8]}_{name}"


def _save_last_action(payload: dict[str, str]) -> None:
    previous = _load_last_action()
    _cleanup_action_artifacts(previous)
    _atomic_write_json(UNDO_STATE, payload)


def _load_last_action() -> dict[str, str] | None:
    if not UNDO_STATE.exists():
        return None
    try:
        data = json.loads(UNDO_STATE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
        return None
    except (json.JSONDecodeError, OSError):
        return None


def _clear_last_action() -> None:
    try:
        if UNDO_STATE.exists():
            UNDO_STATE.unlink()
    except OSError:
        return


def resolve_path(cwd: Path, value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = cwd / path
    return path.resolve()


def make_folders(cwd: Path, items: list[str]) -> list[Path]:
    try:
        created: list[Path] = []
        for item in items:
            if "," in item:
                parent, child = [part.strip() for part in item.split(",", maxsplit=1)]
                if not parent or not child:
                    raise FileManagerError(f"Invalid nested folder syntax: {item}")
                target = resolve_path(cwd, parent) / child
            else:
                target = resolve_path(cwd, item)
            target.mkdir(parents=True, exist_ok=True)
            created.append(target)
        return created
    except OSError as error:
        raise _wrap_os_error("Unable to create folder(s)", error) from error


def make_files(cwd: Path, names: list[str]) -> list[Path]:
    try:
        created: list[Path] = []
        for name in names:
            target = resolve_path(cwd, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch(exist_ok=True)
            created.append(target)
        return created
    except OSError as error:
        raise _wrap_os_error("Unable to create file(s)", error) from error


def list_contents(cwd: Path) -> tuple[list[Path], list[Path]]:
    if not cwd.exists() or not cwd.is_dir():
        raise FileManagerError(f"Directory does not exist: {cwd}")
    directories: list[Path] = []
    files: list[Path] = []
    try:
        for entry in sorted(cwd.iterdir(), key=lambda item: item.name.lower()):
            if entry.is_dir():
                directories.append(entry)
            else:
                files.append(entry)
    except OSError as error:
        raise _wrap_os_error(f"Unable to list directory: {cwd}", error) from error
    return directories, files


def change_directory(cwd: Path, folder: str) -> Path:
    target = resolve_path(cwd, folder)
    if not target.exists() or not target.is_dir():
        raise FileManagerError(f"Not a valid directory: {folder}")
    return target


def delete_target(cwd: Path, name: str, recursive: bool = False) -> Path:
    target = resolve_path(cwd, name)
    if not target.exists():
        raise FileManagerError(f"Target does not exist: {name}")
    _ensure_not_critical_path(target, "delete")
    if target.is_dir() and not recursive:
        raise FileManagerError("Folder deletion requires confirmation")
    try:
        UNDO_DIR.mkdir(parents=True, exist_ok=True)
        backup = UNDO_DIR / _action_token(target.name)
        shutil.move(str(target), str(backup))
        _save_last_action({"type": "delete", "original": str(target), "backup": str(backup)})
        return target
    except OSError as error:
        raise _wrap_os_error(f"Unable to delete target: {name}", error) from error


def rename_target(cwd: Path, old_name: str, new_name: str) -> tuple[Path, Path]:
    source = resolve_path(cwd, old_name)
    destination = resolve_path(cwd, new_name)
    if not source.exists():
        raise FileManagerError(f"Target does not exist: {old_name}")
    _ensure_not_critical_path(source, "rename")
    if destination.exists():
        raise FileManagerError(f"Destination already exists: {new_name}")
    try:
        source.rename(destination)
        _save_last_action({"type": "rename", "source": str(source), "destination": str(destination)})
        return source, destination
    except OSError as error:
        raise _wrap_os_error(f"Unable to rename target: {old_name}", error) from error


def copy_file(cwd: Path, source_name: str, destination_name: str) -> tuple[Path, Path]:
    source = resolve_path(cwd, source_name)
    destination = resolve_path(cwd, destination_name)
    if not source.exists():
        raise FileManagerError(f"Source does not exist: {source_name}")
    if source.is_dir():
        raise FileManagerError("Copy command supports files only")
    if destination.is_dir():
        destination = destination / source.name
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        return source, destination
    except OSError as error:
        raise _wrap_os_error(f"Unable to copy file: {source_name}", error) from error


def move_target(cwd: Path, source_name: str, destination_name: str) -> tuple[Path, Path]:
    source = resolve_path(cwd, source_name)
    destination = resolve_path(cwd, destination_name)
    if not source.exists():
        raise FileManagerError(f"Source does not exist: {source_name}")
    _ensure_not_critical_path(source, "move")
    if destination.is_dir():
        destination = destination / source.name
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        moved_to = Path(shutil.move(str(source), str(destination))).resolve()
        _save_last_action({"type": "move", "source": str(source), "destination": str(moved_to)})
        return source, moved_to
    except OSError as error:
        raise _wrap_os_error(f"Unable to move target: {source_name}", error) from error


def info_target(cwd: Path, name: str) -> FileInfo:
    target = resolve_path(cwd, name)
    if not target.exists():
        raise FileManagerError(f"Target does not exist: {name}")
    try:
        stat = target.stat()
    except OSError as error:
        raise _wrap_os_error(f"Unable to read file metadata: {name}", error) from error
    created_timestamp = getattr(stat, "st_birthtime", stat.st_ctime)
    return FileInfo(
        path=target,
        size=stat.st_size,
        created=datetime.fromtimestamp(created_timestamp).isoformat(sep=" ", timespec="seconds"),
        modified=datetime.fromtimestamp(stat.st_mtime).isoformat(sep=" ", timespec="seconds"),
        is_dir=target.is_dir(),
    )


def search_names(cwd: Path, pattern: str) -> list[Path]:
    if not pattern.strip():
        raise FileManagerError("Search pattern cannot be empty")
    matches: list[Path] = []
    try:
        for root, dirs, files in os.walk(cwd):
            entries = [*dirs, *files]
            for entry in entries:
                if pattern.lower() in entry.lower():
                    matches.append((Path(root) / entry).resolve())
    except OSError as error:
        raise _wrap_os_error(f"Unable to search in directory: {cwd}", error) from error
    return sorted(matches)


def _load_trash_index() -> dict[str, str]:
    if not TRASH_INDEX.exists():
        return {}
    try:
        return json.loads(TRASH_INDEX.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _save_trash_index(data: dict[str, str]) -> None:
    _atomic_write_json(TRASH_INDEX, data)


def send_to_trash(cwd: Path, name: str) -> str:
    target = resolve_path(cwd, name)
    if not target.exists():
        raise FileManagerError(f"Target does not exist: {name}")
    try:
        TRASH_DIR.mkdir(parents=True, exist_ok=True)
        token = _action_token(target.name)
        trashed = TRASH_DIR / token
        shutil.move(str(target), str(trashed))
        index = _load_trash_index()
        index[token] = str(target)
        _save_trash_index(index)
        _save_last_action({"type": "trash", "token": token, "original": str(target)})
        return token
    except OSError as error:
        raise _wrap_os_error(f"Unable to move target to trash: {name}", error) from error


def list_trash() -> dict[str, str]:
    return _load_trash_index()


def clear_trash() -> int:
    index = _load_trash_index()
    removed = 0

    try:
        for token in list(index.keys()):
            trashed_path = TRASH_DIR / token
            if trashed_path.exists():
                if trashed_path.is_dir():
                    shutil.rmtree(trashed_path)
                else:
                    trashed_path.unlink()
                removed += 1
            del index[token]

        if TRASH_DIR.exists():
            for entry in TRASH_DIR.iterdir():
                if entry.name == TRASH_INDEX.name:
                    continue
                if entry.is_dir():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
                removed += 1

        _save_trash_index(index)
        return removed
    except OSError as error:
        raise _wrap_os_error("Unable to clear trash", error) from error


def restore_from_trash(item: str, destination: str | None = None) -> Path:
    index = _load_trash_index()
    if item not in index:
        raise FileManagerError(f"Trash item not found: {item}")
    source = TRASH_DIR / item
    if not source.exists():
        raise FileManagerError("Trash item missing on disk")
    target = Path(destination).expanduser().resolve() if destination else Path(index[item]).resolve()
    if target.exists():
        raise FileManagerError(f"Cannot restore: destination already exists: {target}")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        restored = Path(shutil.move(str(source), str(target))).resolve()
        del index[item]
        _save_trash_index(index)
        return restored
    except OSError as error:
        raise _wrap_os_error(f"Unable to restore trash item: {item}", error) from error


def undo_last_action() -> str:
    action = _load_last_action()
    if not action:
        raise FileManagerError("No destructive action to undo")

    action_type = action.get("type")
    if action_type == "delete":
        original = Path(action["original"]).resolve()
        backup = Path(action["backup"]).resolve()
        if not backup.exists():
            raise FileManagerError("Cannot undo delete: backup data is missing")
        if original.exists():
            raise FileManagerError("Cannot undo delete: original path already exists")
        try:
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(backup), str(original))
            _clear_last_action()
            return f"Undid delete: {original}"
        except OSError as error:
            raise _wrap_os_error("Cannot undo delete", error) from error

    if action_type in {"move", "rename"}:
        source = Path(action["source"]).resolve()
        destination = Path(action["destination"]).resolve()
        if not destination.exists():
            raise FileManagerError("Cannot undo move/rename: destination no longer exists")
        if source.exists():
            raise FileManagerError("Cannot undo move/rename: source path already exists")
        try:
            source.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(destination), str(source))
            _clear_last_action()
            return f"Undid {action_type}: {destination} -> {source}"
        except OSError as error:
            raise _wrap_os_error(f"Cannot undo {action_type}", error) from error

    if action_type == "trash":
        token = action.get("token")
        original = action.get("original")
        if not token or not original:
            raise FileManagerError("Cannot undo trash: invalid action metadata")
        restore_from_trash(token, original)
        _clear_last_action()
        return f"Undid trash: restored {original}"

    raise FileManagerError(f"Unknown undo action type: {action_type}")


def describe_last_action() -> str:
    action = _load_last_action()
    if not action:
        raise FileManagerError("No destructive action to show")

    action_type = action.get("type")
    if action_type == "delete":
        return f"Pending undo: delete -> restore {action.get('original', '<unknown>')}"
    if action_type == "move":
        return f"Pending undo: move -> {action.get('destination', '<unknown>')} back to {action.get('source', '<unknown>')}"
    if action_type == "rename":
        return f"Pending undo: rename -> {action.get('destination', '<unknown>')} back to {action.get('source', '<unknown>')}"
    if action_type == "trash":
        return f"Pending undo: trash -> restore token {action.get('token', '<unknown>')} to {action.get('original', '<unknown>')}"
    return f"Pending undo: unknown action type '{action_type}'"


def copy_path_to_clipboard(cwd: Path, target_name: str) -> Path:
    target = resolve_path(cwd, target_name)
    if not target.exists():
        raise FileManagerError(f"Target does not exist: {target_name}")
    text = str(target)
    commands = [
        ["wl-copy"],
        ["xclip", "-selection", "clipboard"],
        ["xsel", "--clipboard", "--input"],
    ]
    for command in commands:
        try:
            process = subprocess.run(command, input=text, text=True, check=False, capture_output=True)
            if process.returncode == 0:
                return target
        except FileNotFoundError:
            continue
        except OSError as error:
            raise _wrap_os_error("Clipboard operation failed", error) from error
    raise FileManagerError("No clipboard utility found (install wl-copy, xclip, or xsel)")


def build_tree_lines(cwd: Path, target_name: str = ".", depth: int | None = None) -> list[str]:
    target = resolve_path(cwd, target_name)
    if not target.exists():
        raise FileManagerError(f"Target does not exist: {target_name}")

    root_label = f"{target.name}/" if target.is_dir() else target.name
    lines = [root_label or str(target)]
    if not target.is_dir():
        return lines

    def walk(path: Path, prefix: str, level: int) -> None:
        if depth is not None and level > depth:
            return
        try:
            entries = sorted(path.iterdir(), key=lambda item: item.name.lower())
        except PermissionError:
            lines.append(f"{prefix}└── [Permission denied]")
            return
        except OSError as error:
            raise _wrap_os_error(f"Unable to read directory tree: {path}", error) from error

        for index, entry in enumerate(entries):
            is_last = index == len(entries) - 1
            connector = "└── " if is_last else "├── "
            label = f"{entry.name}/" if entry.is_dir() else entry.name
            lines.append(f"{prefix}{connector}{label}")
            if entry.is_dir() and (depth is None or level < depth):
                child_prefix = prefix + ("    " if is_last else "│   ")
                walk(entry, child_prefix, level + 1)

    walk(target, "", 1)
    return lines
