"""Action contract model — parsed from ``action.yml`` metadata.

An :class:`ActionSpec` captures the typed input/output contract of a GitHub
Action so that downstream modules (graph, compiler, validation) can reason
about data flow without fetching YAML at every step.

Where the metadata comes from depends on the ``uses:`` value (:func:`action_kind`):

- ``./path``, an action kept in the same repository, is read from disk;
- ``owner/repo/path@ref`` is fetched from GitHub, anonymously first, then with the token
  in ``GH_TOKEN`` or ``GITHUB_TOKEN`` if there is one (an action in a private repository).
  What was fetched is kept (:func:`action_cache_dir`): a full commit SHA never changes and
  is not fetched again, a branch or tag is read from there only when GitHub is not reached;
- ``docker://image`` has no metadata, so no contract.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from reci.yaml_gen import load_yaml_string

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Name normalization
# ---------------------------------------------------------------------------

_NORMALIZE_RE = re.compile(r"[-\s]+")


def normalize_name(name: str) -> str:
    """Canonical form: lowercase, hyphens/spaces → underscores.

    >>> normalize_name('python-version')
    'python_version'
    >>> normalize_name('Root Dir')
    'root_dir'
    """
    return _NORMALIZE_RE.sub("_", name.strip().lower())


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class InputSpec:
    """One declared input of a GitHub Action.

    *name* is normalized (used for matching); *original_name* is the spelling
    in ``action.yml`` (used when emitting, since GitHub does not map ``_`` to
    ``-``).
    """

    name: str  # normalized
    required: bool = False
    default: str | None = None
    description: str = ""
    original_name: str = ""

    @property
    def emitted_name(self) -> str:
        """The spelling to write into a workflow."""
        return self.original_name or self.name


@dataclass(frozen=True)
class OutputSpec:
    """One declared output of a GitHub Action (see :class:`InputSpec`)."""

    name: str  # normalized
    description: str = ""
    original_name: str = ""

    @property
    def emitted_name(self) -> str:
        """The spelling to write into a workflow."""
        return self.original_name or self.name


@dataclass(frozen=True)
class ActionSpec:
    """The typed contract of a single GitHub Action.

    *inputs* and *outputs* are keyed by **normalized** name.
    """

    ref: str
    inputs: dict[str, InputSpec] = field(default_factory=dict)
    outputs: dict[str, OutputSpec] = field(default_factory=dict)
    #: ``runs.using: composite``.  Only a composite action must declare every
    #: output it sets; a JavaScript or Docker action may set undeclared ones.
    composite: bool = False


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ("true", "yes", "1")
    return bool(value)


def parse_action_spec(ref: str, *, action_yml_data: dict) -> ActionSpec:
    """Build an :class:`ActionSpec` from a ref string and parsed action.yml data."""
    inputs: dict[str, InputSpec] = {}
    for name, meta in (action_yml_data.get("inputs") or {}).items():
        meta = meta or {}
        norm = normalize_name(name)
        inputs[norm] = InputSpec(
            name=norm,
            required=_parse_bool(meta.get("required", False)),
            default=meta.get("default"),
            description=str(meta.get("description", "")),
            original_name=name,
        )

    outputs: dict[str, OutputSpec] = {}
    for name, meta in (action_yml_data.get("outputs") or {}).items():
        meta = meta or {}
        norm = normalize_name(name)
        outputs[norm] = OutputSpec(
            name=norm,
            description=str(meta.get("description", "")),
            original_name=name,
        )

    runs = action_yml_data.get("runs")
    composite = isinstance(runs, dict) and runs.get("using") == "composite"
    return ActionSpec(ref=ref, inputs=inputs, outputs=outputs, composite=composite)


# Reading and fetching
# ---------------------------------------------------------------------------

#: The names GitHub gives an action's metadata file, in the order it looks for them.
_METADATA_FILES = ("action.yml", "action.yaml")
#: Variables that may hold a GitHub token, in the order the ``gh`` command reads them.
_TOKEN_VARS = ("GH_TOKEN", "GITHUB_TOKEN")
_FULL_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_IMAGE = re.compile(r"docker://[^\s/]\S*")


def action_kind(ref: str) -> str:
    """Where a ``uses:`` value points: ``"local"``, ``"docker"`` or ``"github"``.

    >>> action_kind("./.github/actions/build"), action_kind("docker://alpine:3.20")
    ('local', 'docker')
    >>> action_kind("actions/checkout@v4")
    'github'
    """
    if _IMAGE.fullmatch(ref):
        return "docker"
    if ref.startswith("./"):  # GitHub takes no other spelling, "../out" or "." included
        return "local"
    return "github"


def _parse_ref(ref: str) -> tuple[str, str, str, str]:
    """Split ``owner/repo/path@tag`` into (owner, repo, subpath, tag).

    >>> _parse_ref('i2mint/wads/actions/run-tests@master')
    ('i2mint', 'wads', 'actions/run-tests', 'master')
    >>> _parse_ref('actions/checkout@v4')
    ('actions', 'checkout', '', 'v4')
    """
    at_parts = ref.split("@", 1)
    tag = at_parts[1] if len(at_parts) > 1 else "main"
    path_parts = at_parts[0].split("/", 2)
    owner = path_parts[0]
    repo = path_parts[1] if len(path_parts) > 1 else ""
    subpath = path_parts[2] if len(path_parts) > 2 else ""
    return owner, repo, subpath, tag


def _raw_url(owner: str, repo: str, tag: str, subpath: str) -> str:
    base = f"https://raw.githubusercontent.com/{owner}/{repo}/{tag}"
    return f"{base}/{subpath}" if subpath else base


class ActionFetchError(Exception):
    """Raised when an action.yml cannot be retrieved."""


def action_cache_dir() -> Path:
    """The folder that keeps fetched action files: ``reci/actions`` in the user's cache."""
    base = os.environ.get("XDG_CACHE_HOME", "")
    if os.path.isabs(base):  # the XDG specification: a relative one is ignored
        return Path(base) / "reci" / "actions"
    if sys.platform == "win32" and (base := os.environ.get("LOCALAPPDATA")):
        return Path(base) / "reci" / "actions"
    return Path.home() / ".cache" / "reci" / "actions"


def _cache_file(ref: str) -> Path:
    # named by a hash: refs hold slashes, and may differ only in case
    return action_cache_dir() / f"{hashlib.sha256(ref.encode()).hexdigest()}.yml"


def _read_cached(ref: str) -> dict | None:
    """The copy kept of ``ref``, or None: there is none, or it is damaged."""
    try:
        text = _cache_file(ref).read_text(encoding="utf-8")
        return _metadata(text, source=ref)
    except (OSError, UnicodeDecodeError, RuntimeError, ActionFetchError):
        return None  # RuntimeError: no home folder


def _write_cached(ref: str, text: str) -> None:
    """Keep ``text``; a cache that cannot be written is no reason to fail."""
    try:
        path = _cache_file(ref)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # written whole, then moved into place; mkstemp makes it readable by its owner only
        fd, partial = tempfile.mkstemp(dir=path.parent)
        with open(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(partial, path)
    except (OSError, RuntimeError):
        logger.debug("could not keep a copy of %s", ref, exc_info=True)


def _metadata(text: str, *, source: str) -> dict:
    """``text`` parsed as the metadata of an action, its shape checked."""
    try:
        data = load_yaml_string(text)
    except Exception as e:  # noqa: BLE001 - ruamel's errors share no public base
        raise ActionFetchError(f"{source} is not valid YAML: {e}") from e
    if not isinstance(data, dict):
        raise ActionFetchError(f"{source} is not an action: it holds no mapping")
    for key in ("inputs", "outputs"):
        declared = data.get(key) or {}
        if not isinstance(declared, dict):
            raise ActionFetchError(f"{source}: '{key}' is not a mapping")
        for name, meta in declared.items():
            if not isinstance(name, str) or not isinstance(meta or {}, dict):
                raise ActionFetchError(f"{source}: '{key}' has a malformed '{name}'")
    return data


def _token() -> str | None:
    """The first GitHub token the environment holds that a request can carry."""
    for token in (os.environ.get(var, "").strip() for var in _TOKEN_VARS):
        if token and token.isascii() and token.isprintable():
            return token
    return None


def _get(url: str) -> tuple[str | None, bool]:
    """``(text, reached)`` of ``url`` on GitHub, ``reached`` when each request got an answer
    about the file. The token is sent only for a file that cannot be read without one, and
    httpx drops it when redirected to another host."""
    token = _token()
    reached = True
    for headers in ({}, {"Authorization": f"Bearer {token}"}) if token else ({},):
        kwargs = {"headers": headers} if headers else {}
        try:
            resp = httpx.get(url, follow_redirects=True, timeout=15, **kwargs)
        except httpx.HTTPError:
            return None, False
        if resp.status_code == 200:
            return resp.text, True
        # 429 and 5xx say nothing about whether the file is there
        reached = reached and resp.status_code != 429 and resp.status_code < 500
    return None, reached


def fetch_action_yml(ref: str) -> dict:
    """Fetch and parse an ``action.yml`` (or ``action.yaml``) from GitHub.

    A ref that names a full commit SHA is read from the cache when it is there; any other
    only when GitHub cannot be reached, with a warning in the log.
    """
    owner, repo, subpath, tag = _parse_ref(ref)
    if owner in ("", ".", "..") or not repo:
        raise ActionFetchError(
            f"'{ref}' is not an action: write owner/repo[/path]@ref, ./path or "
            "docker://image"
        )
    if _FULL_SHA.fullmatch(tag) and (data := _read_cached(ref)) is not None:
        return data
    base = _raw_url(owner, repo, tag, subpath)
    urls = [f"{base}/{name}" for name in _METADATA_FILES]
    all_reached = True
    for url in urls:
        text, reached = _get(url)
        if text is not None:
            data = _metadata(text, source=url)
            _write_cached(ref, text)
            return data
        all_reached = all_reached and reached
    tried = "Tried:\n" + "\n".join(f"  - {u}" for u in urls)
    if all_reached:
        hint = (
            "It is not there, or the token in GH_TOKEN or GITHUB_TOKEN cannot read it. "
            if _token()
            else "If its repository is private, set GH_TOKEN to a token that can read it. "
        )
        raise ActionFetchError(f"Could not fetch action.yml for '{ref}'. {hint}{tried}")
    if (data := _read_cached(ref)) is not None:
        logger.warning("GitHub was not reached: using the last copy read of %s", ref)
        return data
    raise ActionFetchError(
        f"Could not fetch action.yml for '{ref}': GitHub was not reached. {tried}"
    )


def read_local_action_yml(ref: str, *, root: str | os.PathLike = ".") -> dict:
    """Read the metadata of ``./path``, an action kept in the repository at ``root``."""
    files = [Path(root) / ref / name for name in _METADATA_FILES]
    for file in files:
        if file.is_file():
            try:
                text = file.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as e:
                raise ActionFetchError(f"{file} cannot be read: {e}") from e
            return _metadata(text, source=str(file))
    raise ActionFetchError(
        f"No action.yml for the local action '{ref}'. Looked for:\n"
        + "\n".join(f"  - {f}" for f in files)
    )


def action_spec_from_ref(
    ref: str, *, root: str | os.PathLike = "."
) -> ActionSpec:
    """The :class:`ActionSpec` of a ``uses:`` value: fetched from GitHub, or read from the
    repository at ``root`` when it is a local action (``./path``)."""
    kind = action_kind(ref)
    if kind == "docker":
        raise ActionFetchError(f"'{ref}' is a container image: it has no action.yml")
    if kind == "local":
        data = read_local_action_yml(ref, root=root)
    else:
        data = fetch_action_yml(ref)
    return parse_action_spec(ref, action_yml_data=data)


# ---------------------------------------------------------------------------
# Manual declaration from recipe
# ---------------------------------------------------------------------------


def action_spec_from_declaration(
    ref: str,
    *,
    inputs: dict[str, dict] | None = None,
    outputs: list[str] | None = None,
) -> ActionSpec:
    """Build an :class:`ActionSpec` from inline recipe declarations.

    Used when the recipe manually annotates inputs/outputs for a ``run:``
    step or overrides the fetched metadata.
    """
    parsed_inputs: dict[str, InputSpec] = {}
    for name, meta in (inputs or {}).items():
        norm = normalize_name(name)
        parsed_inputs[norm] = InputSpec(
            name=norm,
            required=_parse_bool(meta.get("required", False)),
            default=meta.get("default"),
            description=str(meta.get("description", "")),
            original_name=name,
        )

    parsed_outputs: dict[str, OutputSpec] = {}
    for name in outputs or []:
        norm = normalize_name(name)
        parsed_outputs[norm] = OutputSpec(name=norm, original_name=name)

    return ActionSpec(ref=ref, inputs=parsed_inputs, outputs=parsed_outputs)


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def action_local_name(ref: str) -> str:
    """Extract the last path segment of an action ref, normalized; for a local action or an
    image, with what a step id cannot hold replaced (GitHub takes letters, digits, ``_``
    and ``-``).

    >>> action_local_name('i2mint/wads/actions/run-tests@master')
    'run_tests'
    >>> action_local_name('actions/checkout@v4')
    'checkout'
    >>> action_local_name('./tools/run-it/'), action_local_name('docker://alpine:3.20')
    ('run_it', 'alpine_3_20')
    """
    without_tag = ref.split("@", 1)[0].rstrip("/")
    last_segment = without_tag.rsplit("/", 1)[-1]
    if action_kind(ref) != "github":
        last_segment = re.sub(r"[^A-Za-z0-9_-]+", "_", last_segment).strip("_")
    return normalize_name(last_segment)
