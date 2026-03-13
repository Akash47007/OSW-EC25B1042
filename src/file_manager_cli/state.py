from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


DEFAULT_STATE_FILE = Path.home() / ".file_manager_app_state.json"


@dataclass
class AppState:
    cwd: Path
    previous_cwd: Path | None = None


class StateStore:
    def __init__(self, path: Path = DEFAULT_STATE_FILE) -> None:
        self.path = path

    def load(self) -> AppState:
        if not self.path.exists():
            return AppState(cwd=Path.cwd())
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            cwd = Path(data.get("cwd", str(Path.cwd())))
            if not cwd.exists() or not cwd.is_dir():
                cwd = Path.cwd()
            previous = data.get("previous_cwd")
            previous_cwd: Path | None = None
            if previous:
                previous_path = Path(previous)
                if previous_path.exists() and previous_path.is_dir():
                    previous_cwd = previous_path
            return AppState(cwd=cwd, previous_cwd=previous_cwd)
        except (json.JSONDecodeError, OSError):
            return AppState(cwd=Path.cwd())

    def save(self, state: AppState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cwd": str(state.cwd.resolve()),
            "previous_cwd": str(state.previous_cwd.resolve()) if state.previous_cwd else None,
        }
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_path.replace(self.path)
