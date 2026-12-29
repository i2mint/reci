"""PackageJsonAdapter — reads ``"ci"`` key from package.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reci.adapters._flat import flatten as _flatten, merge_flat


class PackageJsonAdapter:
    """Read/write CI config from ``"ci"`` key in package.json."""

    def read_ci(self, path: str) -> dict[str, Any] | None:
        """The ``"ci"`` mapping, None when there is none or it is empty in another way
        (``false``, ``""``); ``ValueError`` for anything else."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("it holds no mapping")
        ci = data.get("ci")
        if ci and not isinstance(ci, dict):
            raise ValueError('"ci" is not a mapping')
        return ci if isinstance(ci, dict) else None

    def read(self, path: str) -> dict[str, Any]:
        return _flatten(self.read_ci(path) or {})

    def write(self, path: str, config: dict[str, Any]) -> None:
        if Path(path).exists():
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {}
        if not isinstance(data.get("ci"), dict):  # missing, null or false
            data["ci"] = {}
        merge_flat(data["ci"], config)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")

    def default_path(self) -> str:
        return "package.json"
