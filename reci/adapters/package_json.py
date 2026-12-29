"""PackageJsonAdapter — reads ``"ci"`` key from package.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reci.adapters._flat import flatten as _flatten, merge_flat


class PackageJsonAdapter:
    """Read/write CI config from ``"ci"`` key in package.json."""

    def read_ci(self, path: str) -> dict[str, Any] | None:
        """The ``"ci"`` mapping, None when there is none; ``ValueError`` for anything else."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        ci = data.get("ci") if isinstance(data, dict) else data
        if ci is not None and not isinstance(ci, dict):
            raise ValueError(f'"ci" in {path} is not a mapping')
        return ci

    def read(self, path: str) -> dict[str, Any]:
        return _flatten(self.read_ci(path) or {})

    def write(self, path: str, config: dict[str, Any]) -> None:
        if Path(path).exists():
            with open(path) as f:
                data = json.load(f)
        else:
            data = {}
        if not isinstance(data.get("ci"), dict):  # missing or null
            data["ci"] = {}
        merge_flat(data["ci"], config)
        with open(path, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")

    def default_path(self) -> str:
        return "package.json"
