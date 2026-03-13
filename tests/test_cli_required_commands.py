from __future__ import annotations

from pathlib import Path

import file_manager_cli.cli as cli_module
from file_manager_cli.cli import execute_command
from file_manager_cli.state import AppState, StateStore


class InMemoryStateStore(StateStore):
    def __init__(self, cwd: Path):
        self._state = AppState(cwd=cwd)

    def load(self) -> AppState:
        return self._state

    def save(self, state: AppState) -> None:
        self._state = state


def run_cmd(tmp_path: Path, *args: str, input_reply: str = "y") -> int:
    output: list[str] = []
    store = InMemoryStateStore(tmp_path)
    return execute_command(
        list(args),
        state_store=store,
        input_fn=lambda _: input_reply,
        output_fn=output.append,
        use_color=False,
    )


def test_required_lifecycle(tmp_path: Path) -> None:
    assert run_cmd(tmp_path, "folders", "a", "b") == 0
    assert run_cmd(tmp_path, "folders", "a,c") == 0
    assert run_cmd(tmp_path, "files", "a/file1.txt", "root.txt") == 0
    assert run_cmd(tmp_path, "copy", "root.txt", "a/root_copy.txt") == 0
    assert run_cmd(tmp_path, "move", "a/root_copy.txt", "b") == 0
    assert run_cmd(tmp_path, "rename", "root.txt", "root2.txt") == 0
    assert run_cmd(tmp_path, "info", "root2.txt") == 0
    assert run_cmd(tmp_path, "delete", "root2.txt") == 0


def test_cd_and_pwd(tmp_path: Path) -> None:
    store = InMemoryStateStore(tmp_path)
    output: list[str] = []
    execute_command(["folders", "next"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert execute_command(["cd", "next"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert store.load().cwd == (tmp_path / "next").resolve()


def test_back_and_cd_dash(tmp_path: Path) -> None:
    store = InMemoryStateStore(tmp_path)
    output: list[str] = []
    execute_command(["folders", "a", "b"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)

    assert execute_command(["cd", "a"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert store.load().cwd == (tmp_path / "a").resolve()

    assert execute_command(["cd", "../b"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert store.load().cwd == (tmp_path / "b").resolve()

    assert execute_command(["back"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert store.load().cwd == (tmp_path / "a").resolve()

    assert execute_command(["cd", "-"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert store.load().cwd == (tmp_path / "b").resolve()


def test_back_without_previous_fails(tmp_path: Path) -> None:
    store = InMemoryStateStore(tmp_path)
    output: list[str] = []
    assert execute_command(["back"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 1
    assert "No previous directory found" in output[-1]


def test_delete_folder_prompts(tmp_path: Path) -> None:
    store = InMemoryStateStore(tmp_path)
    output: list[str] = []
    execute_command(["folders", "d1"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False)
    assert execute_command(["delete", "d1"], state_store=store, output_fn=output.append, input_fn=lambda _: "n", use_color=False) == 1
    assert (tmp_path / "d1").exists()
    assert execute_command(["delete", "d1", "--yes"], state_store=store, output_fn=output.append, input_fn=lambda _: "y", use_color=False) == 0
    assert not (tmp_path / "d1").exists()


def test_main_uses_sys_argv(monkeypatch) -> None:
    captured: dict[str, list[str]] = {}

    def fake_execute(argv: list[str], state_store: StateStore) -> int:
        captured["argv"] = argv
        return 0

    monkeypatch.setattr(cli_module, "execute_command", fake_execute)
    monkeypatch.setattr(cli_module.sys, "argv", ["file-explorer", "folders", "x"])

    assert cli_module.main() == 0
    assert captured["argv"] == ["folders", "x"]
