"""YamlAdapter — reads ``.ci.yml`` via ruamel.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ruamel.yaml.error import YAMLError

from reci.adapters._flat import flatten as _flatten, merge_flat
from reci.yaml_gen import load_yaml, _make_yaml


class YamlAdapter:
    """Read/write CI config from a ``.ci.yml`` file."""

    def _load(self, path: str) -> Any:
        try:
            return load_yaml(path)
        except YAMLError as e:  # no ValueError, unlike what json raises
            raise ValueError(" ".join(str(e).split())) from e

    def holds_config(self, path: str) -> bool:
        """Whether ``path`` can be reci's: False for a list or a text. A file that
        cannot be read can, and :meth:`read` says what is wrong with it."""
        try:
            data = self._load(path)
        except (OSError, ValueError):
            return True
        return data is None or isinstance(data, dict)

    def read(self, path: str) -> dict[str, Any]:
        data = self._load(path)
        if not isinstance(data, dict):
            return {}
        return _flatten(data)

    def write(self, path: str, config: dict[str, Any]) -> None:
        existing = self._load(path) if Path(path).exists() else {}
        comments: list[str] = []
        if (
            existing is None
        ):  # an empty file; ruamel keeps the comments of a mapping only
            lines = Path(path).read_text().splitlines()
            comments = [line + "\n" for line in lines if line.lstrip().startswith("#")]
        data = existing if isinstance(existing, dict) else {}
        merge_flat(data, config)
        with open(path, "w") as f:
            f.writelines(comments)
            _make_yaml().dump(data, f)

    def default_path(self) -> str:
        return ".ci.yml"
