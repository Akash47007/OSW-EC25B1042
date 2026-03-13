from __future__ import annotations

from pathlib import Path

import file_manager_cli.cli as cli_module
import file_manager_cli.fs_ops as fs_ops
import file_manager_cli.shell as shell_module
import file_manager_cli.tui as tui_module
from file_manager_cli.cli import execute_command
from file_manager_cli.state import AppState, StateStore


class InMemoryStateStore(StateStore):
    def __init__(self, cwd: Path):
        self._state = AppState(cwd=cwd)

    def load(self) -> AppState:
        return self._state

    def save(self, state: AppState) -> None:
        self._state = state


def test_search_and_trash_restore(tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    assert execute_command(["files", "alpha.txt", "beta.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert execute_command(["search", "alp"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert any("alpha.txt" in line for line in output)

    output.clear()
    assert execute_command(["trash", "alpha.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    token = output[-1].split(":", maxsplit=1)[-1].strip()
    assert execute_command(["restore", token], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert (tmp_path / "alpha.txt").exists()


def test_path_command_prints_absolute_path(tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    assert execute_command(["files", "sample.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0

    output.clear()
    assert execute_command(["path", "sample.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert output[-1] == str((tmp_path / "sample.txt").resolve())


def test_copypath_falls_back_to_manual_message(tmp_path: Path, monkeypatch) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    assert execute_command(["files", "sample.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0

    def fake_copy_path_to_clipboard(cwd: Path, target_name: str) -> Path:
        raise cli_module.FileManagerError("No clipboard utility found (install wl-copy, xclip, or xsel)")

    monkeypatch.setattr(cli_module, "copy_path_to_clipboard", fake_copy_path_to_clipboard)
    output.clear()
    assert execute_command(["copypath", "sample.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert "Clipboard utility not found" in output[-1]


def test_gui_mode_dispatches(tmp_path: Path, monkeypatch) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)

    def fake_start_gui(**kwargs) -> int:
        return 0

    monkeypatch.setattr(tui_module, "start_gui", fake_start_gui)
    assert execute_command(["gui"], state_store=store, output_fn=output.append, input_fn=lambda _: "0", use_color=False) == 0


def test_help_includes_gui_command() -> None:
    parser = cli_module.build_parser()
    help_text = parser.format_help()
    assert "gui" in help_text


def test_tree_view_outputs_structure(tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    execute_command(["folders", "docs", "docs,images"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    execute_command(["files", "docs/readme.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)

    output.clear()
    assert execute_command(["tree", "docs"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert any("images/" in line for line in output)
    assert any("readme.txt" in line for line in output)


def test_trash_clear_and_undo_delete(tmp_path: Path, monkeypatch) -> None:
    trash_dir = tmp_path / ".trash"
    undo_dir = tmp_path / ".undo"
    monkeypatch.setattr(fs_ops, "TRASH_DIR", trash_dir)
    monkeypatch.setattr(fs_ops, "TRASH_INDEX", trash_dir / "index.json")
    monkeypatch.setattr(fs_ops, "UNDO_DIR", undo_dir)
    monkeypatch.setattr(fs_ops, "UNDO_STATE", undo_dir / "last_action.json")

    output: list[str] = []
    store = InMemoryStateStore(tmp_path)

    assert execute_command(["files", "to_delete.txt", "trash_me.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert execute_command(["delete", "to_delete.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert not (tmp_path / "to_delete.txt").exists()

    output.clear()
    assert execute_command(["undo"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert (tmp_path / "to_delete.txt").exists()

    output.clear()
    assert execute_command(["trash", "trash_me.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert execute_command(["trash-clear"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert any("Cleared trash items:" in line for line in output)


def test_undo_move(tmp_path: Path, monkeypatch) -> None:
    undo_dir = tmp_path / ".undo"
    monkeypatch.setattr(fs_ops, "UNDO_DIR", undo_dir)
    monkeypatch.setattr(fs_ops, "UNDO_STATE", undo_dir / "last_action.json")

    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    execute_command(["files", "f.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    execute_command(["folders", "dest"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)

    assert execute_command(["move", "f.txt", "dest"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert not (tmp_path / "f.txt").exists()
    assert (tmp_path / "dest" / "f.txt").exists()

    assert execute_command(["undo"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert (tmp_path / "f.txt").exists()


def test_undo_show_preview_does_not_consume_action(tmp_path: Path, monkeypatch) -> None:
    undo_dir = tmp_path / ".undo"
    monkeypatch.setattr(fs_ops, "UNDO_DIR", undo_dir)
    monkeypatch.setattr(fs_ops, "UNDO_STATE", undo_dir / "last_action.json")

    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    execute_command(["files", "preview.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert execute_command(["delete", "preview.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0

    output.clear()
    assert execute_command(["undo", "--show"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert any("Pending undo:" in line for line in output)

    output.clear()
    assert execute_command(["undo"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert (tmp_path / "preview.txt").exists()


def test_read_escape_sequence_handles_arrow_formats() -> None:
    sequence_simple = iter(["[", "A"])
    assert tui_module._read_escape_sequence(lambda _: next(sequence_simple, "")) == "[A"
    sequence_o_style = iter(["O", "A"])
    assert tui_module._read_escape_sequence(lambda _: next(sequence_o_style, "")) == "OA"
    sequence = iter(["[", "1", ";", "5", "A"])
    assert tui_module._read_escape_sequence(lambda _: next(sequence, "")) == "[1;5A"


def test_invalid_argument_does_not_crash(tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    code = execute_command(["tree", ".", "--depth", "not-int"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert code == 2


def test_restore_rejects_existing_destination(tmp_path: Path, monkeypatch) -> None:
    trash_dir = tmp_path / ".trash"
    undo_dir = tmp_path / ".undo"
    monkeypatch.setattr(fs_ops, "TRASH_DIR", trash_dir)
    monkeypatch.setattr(fs_ops, "TRASH_INDEX", trash_dir / "index.json")
    monkeypatch.setattr(fs_ops, "UNDO_DIR", undo_dir)
    monkeypatch.setattr(fs_ops, "UNDO_STATE", undo_dir / "last_action.json")

    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    execute_command(["files", "target.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    execute_command(["trash", "target.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    token = output[-1].split(":", maxsplit=1)[-1].strip()

    execute_command(["files", "target.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    code = execute_command(["restore", token], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert code == 1
    assert "destination already exists" in output[-1]


def test_trash_clear_removes_orphan_entries(tmp_path: Path, monkeypatch) -> None:
    trash_dir = tmp_path / ".trash"
    monkeypatch.setattr(fs_ops, "TRASH_DIR", trash_dir)
    monkeypatch.setattr(fs_ops, "TRASH_INDEX", trash_dir / "index.json")

    trash_dir.mkdir(parents=True, exist_ok=True)
    (trash_dir / "orphan.bin").write_text("data", encoding="utf-8")

    removed = fs_ops.clear_trash()
    assert removed == 1
    assert not (trash_dir / "orphan.bin").exists()


def test_overwriting_undo_cleans_old_delete_backup(tmp_path: Path, monkeypatch) -> None:
    undo_dir = tmp_path / ".undo"
    monkeypatch.setattr(fs_ops, "UNDO_DIR", undo_dir)
    monkeypatch.setattr(fs_ops, "UNDO_STATE", undo_dir / "last_action.json")

    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    execute_command(["files", "old.txt", "new.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)

    assert execute_command(["delete", "old.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    first_backup_entries = [entry for entry in undo_dir.iterdir() if entry.name != "last_action.json"]
    assert len(first_backup_entries) == 1

    assert execute_command(["delete", "new.txt"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    backup_entries = [entry for entry in undo_dir.iterdir() if entry.name != "last_action.json"]
    assert len(backup_entries) == 1


def test_cli_handles_oserror_in_command(monkeypatch, tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)

    def raise_oserror(*args, **kwargs):
        raise OSError("simulated failure")

    monkeypatch.setattr(cli_module, "list_contents", raise_oserror)
    code = execute_command(["list"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert code == 1
    assert any("I/O error" in line for line in output)


def test_shell_handles_malformed_input(monkeypatch, tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    commands = iter(["\"unclosed", "exit"])

    monkeypatch.setattr(shell_module, "HISTORY_FILE", tmp_path / ".history")
    monkeypatch.setattr("builtins.input", lambda _="": next(commands))

    code = shell_module.start_shell(state_store=store, output_fn=output.append, use_color=False)
    assert code == 0
    assert any("Input error:" in line for line in output)


def test_status_bar_handles_disk_usage_error(monkeypatch, tmp_path: Path) -> None:
    store = InMemoryStateStore(tmp_path)
    monkeypatch.setattr(tui_module.shutil, "disk_usage", lambda _: (_ for _ in ()).throw(OSError("no disk")))
    text = tui_module._status_bar(store)
    assert "Free: unknown" in text


def test_critical_path_delete_blocked(tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    code = execute_command(["delete", "/", "--yes"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert code == 1
    assert any("Refusing to delete critical path" in line for line in output)


def test_unexpected_error_safe_fail(monkeypatch, tmp_path: Path) -> None:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)

    def blow_up(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli_module, "list_contents", blow_up)
    code = execute_command(["list"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert code == 1
    assert any("Unexpected error" in line for line in output)
