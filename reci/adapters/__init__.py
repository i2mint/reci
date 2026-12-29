"""Config adapter registry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reci.adapters.base import ConfigAdapter


def get_adapter(name: str) -> ConfigAdapter:
    """Get a config adapter by name."""
    if name == "pyproject":
        from reci.adapters.pyproject import PyprojectTomlAdapter

        return PyprojectTomlAdapter()
    if name == "wads":
        from reci.adapters.wads import WadsAdapter

        return WadsAdapter()
    if name == "package-json":
        from reci.adapters.package_json import PackageJsonAdapter

        return PackageJsonAdapter()
    if name == "yaml":
        from reci.adapters.yaml_adapter import YamlAdapter

        return YamlAdapter()
    raise ValueError(f"Unknown config adapter: '{name}'")


def detect_adapter(project_root: str) -> ConfigAdapter | None:
    """Auto-detect the config adapter from project files.

    A ``package.json`` without a ``"ci"`` mapping comes after ``.ci.yml``; one that cannot be
    read, or whose ``"ci"`` holds something that is no mapping, is not reci's and is passed over; so is a
    ``.ci.yml`` that holds a list or a text.
    """
    root = Path(project_root)
    if (root / "pyproject.toml").exists():
        from reci.adapters.pyproject import PyprojectTomlAdapter

        return PyprojectTomlAdapter()
    from reci.adapters.package_json import PackageJsonAdapter

    package_json = PackageJsonAdapter()
    try:
        ci = package_json.read_ci(str(root / "package.json"))
    except (OSError, ValueError):
        package_json = ci = None
    if ci is not None:
        return package_json
    if (root / ".ci.yml").exists():
        from reci.adapters.yaml_adapter import YamlAdapter

        if YamlAdapter().holds_config(str(root / ".ci.yml")):
            return YamlAdapter()
    return package_json


def adapter_for_file(path: str) -> ConfigAdapter:
    """The adapter that reads the config file ``path``, by its name.

    >>> type(adapter_for_file("web/package.json")).__name__
    'PackageJsonAdapter'
    >>> type(adapter_for_file("ci/settings.yaml")).__name__
    'YamlAdapter'
    >>> type(adapter_for_file("pyproject.toml")).__name__
    'PyprojectTomlAdapter'
    """
    names = {".json": "package-json", ".yml": "yaml", ".yaml": "yaml"}
    return get_adapter(names.get(Path(path).suffix.lower(), "pyproject"))
