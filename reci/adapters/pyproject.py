"""PyprojectTomlAdapter — reads ``[tool.ci]`` via tomlkit, round-trip preserving."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import tomlkit
from tomlkit.exceptions import TOMLKitError

from reci.adapters._flat import flatten as _flatten, merge_flat


class PyprojectTomlAdapter:
    """Read/write CI config from ``[tool.ci]`` in pyproject.toml."""

    _section_path: tuple[str, ...] = ("tool", "ci")

    def read(self, path: str) -> dict[str, Any]:
        try:
            with open(path) as f:
                doc = tomlkit.load(f)
        except TOMLKitError as e:  # a key given twice is no ValueError
            raise ValueError(str(e)) from e
        section = doc
        for key in self._section_path:
            section = section.get(key, {})
            if not isinstance(section, Mapping):
                raise ValueError(
                    f"'{key}' of [{'.'.join(self._section_path)}] is not a table"
                )
        return _flatten(dict(section))

    def write(self, path: str, config: dict[str, Any]) -> None:
        if Path(path).exists():
            with open(path) as f:
                doc = tomlkit.load(f)
        else:
            doc = tomlkit.document()

        # Navigate to parent, creating sections as needed
        parent = doc
        for key in self._section_path[:-1]:
            if key not in parent:
                parent[key] = tomlkit.table()
            parent = parent[key]

        last_key = self._section_path[-1]
        if last_key not in parent:
            parent[last_key] = tomlkit.table()

        merge_flat(parent[last_key], config)

        with open(path, "w") as f:
            tomlkit.dump(doc, f)

    def default_path(self) -> str:
        return "pyproject.toml"
