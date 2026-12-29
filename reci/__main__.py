"""CLI entry point — ``python -m reci`` or ``reci`` command."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import cw

from reci.action_spec import (
    ActionFetchError,
    ActionSpec,
    action_kind,
    action_spec_from_ref,
)
from reci.recipe import parse_recipe, RecipeParseError
from reci.graph import RecipeGraph
from reci.compiler import CompilationError, compile_recipe
from reci.config import scaffold_placeholder_keys
from reci.yaml_gen import dump_workflow
from reci.validation.formatters import (
    format_cli,
    format_json,
    format_github_annotations,
)
from reci.adapters import adapter_for_file, detect_adapter, get_adapter


def _config_source(config_adapter: str | None, config_path: str | None):
    """``(adapter, path)`` of the config: what the options name, else what the current
    folder holds (:func:`detect_adapter`), else ``pyproject.toml``."""
    if config_adapter is not None:
        adapter = get_adapter(config_adapter)
    elif config_path is not None:
        adapter = adapter_for_file(config_path)
    else:
        adapter = detect_adapter(".") or get_adapter("pyproject")
    return adapter, config_path or adapter.default_path()


def _load_config(
    *,
    config_adapter: str | None = None,
    config_path: str | None = None,
) -> dict[str, Any]:
    """The config values, saying on stderr which file they come from."""
    adapter, path = _config_source(config_adapter, config_path)
    if not Path(path).exists():
        prefix = "warning: " if config_path is not None else ""
        print(f"{prefix}no config file {path}: no config values", file=sys.stderr)
        return {}
    print(f"config: {path}", file=sys.stderr)
    return _read_or_exit(adapter, path)


def _read_or_exit(adapter, path: str) -> dict[str, Any]:
    """``adapter.read``, turning a file that cannot be read into a clean exit."""
    try:
        return adapter.read(path)
    except (OSError, ValueError) as e:  # what the adapters raise for a malformed file
        print(f"error: cannot read the config file {path}: {e}", file=sys.stderr)
        sys.exit(1)


def _repo_root(*paths: str) -> Path:
    """The repository that holds the first of ``paths`` to be in one, else the current
    folder. GitHub resolves ``uses: ./path`` in the repository of the workflow, so its path
    goes first where it is known."""
    for path in paths:
        # not resolve(): a link counts where it is; abspath() takes out the ".."
        folder = Path(os.path.abspath(path)).parent
        for parent in (folder, *folder.parents):
            if (parent / ".git").exists():  # a file, in a worktree or a submodule
                return parent
    return Path(".")


def _fetch_specs(recipe, *paths: str) -> dict[str, ActionSpec]:
    """The contract of each action of ``recipe``; local ones from the repository of
    ``paths`` (:func:`_repo_root`)."""
    specs: dict[str, ActionSpec] = {}
    refs = [step.uses for job in recipe.jobs.values() for step in job.steps]
    for ref in dict.fromkeys(filter(None, refs)):
        kind = action_kind(ref)
        if kind == "docker":
            continue  # an image has no contract
        where = {"root": _repo_root(*paths)} if kind == "local" else {}
        try:
            specs[ref] = action_spec_from_ref(ref, **where)
        except ActionFetchError as e:
            print(f"warning: {e}", file=sys.stderr)
    return specs


def _compile_or_exit(rec, specs, config) -> dict:
    """:func:`compile_recipe`, turning a :class:`CompilationError` into a clean exit."""
    try:
        return compile_recipe(rec, specs, config=config)
    except CompilationError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


def compile(
    recipe: str,
    *,
    config_adapter: str | None = None,
    config_path: str | None = None,
    output: str = ".github/workflows/ci.yml",
) -> None:
    """Compile a recipe into a GitHub Actions workflow YAML."""
    rec = parse_recipe(recipe)
    specs = _fetch_specs(rec, output, recipe)
    config = _load_config(config_adapter=config_adapter, config_path=config_path)

    # Validate first (its findings explain problems better than a compile
    # error), print warnings, then compile.
    graph = RecipeGraph.from_recipe(rec, specs)
    report = graph.validate(config)
    if report.findings:
        print(format_cli(report), file=sys.stderr)
    if report.has_errors:
        print("Compilation aborted due to errors.", file=sys.stderr)
        sys.exit(1)

    workflow = _compile_or_exit(rec, specs, config)

    # Write output
    out_path = Path(output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        dump_workflow(workflow, stream=f)
    print(f"Wrote {out_path}")


def validate(
    *,
    recipe: str = "recipe.yml",
    config_adapter: str | None = None,
    config_path: str | None = None,
    format: str = "cli",
    max_warnings: int = -1,
) -> None:
    """Validate recipe and config for correctness."""
    rec = parse_recipe(recipe)
    specs = _fetch_specs(rec, recipe)
    config = _load_config(config_adapter=config_adapter, config_path=config_path)

    graph = RecipeGraph.from_recipe(rec, specs)
    report = graph.validate(config)

    # Format output
    formatter = {
        "cli": format_cli,
        "json": format_json,
        "github": format_github_annotations,
    }.get(format, format_cli)
    print(formatter(report))

    # Exit code
    if report.has_errors:
        sys.exit(1)
    if max_warnings >= 0 and report.warning_count > max_warnings:
        print(
            f"Too many warnings: {report.warning_count} (max {max_warnings})",
            file=sys.stderr,
        )
        sys.exit(1)


def scaffold(
    recipe: str,
    *,
    config_adapter: str | None = None,
    config_path: str | None = None,
    output: str = ".github/workflows/ci.yml",
) -> None:
    """Generate workflow YAML and config skeleton."""
    rec = parse_recipe(recipe)
    specs = _fetch_specs(rec, output, recipe)

    adapter, path = _config_source(config_adapter, config_path)

    # Read existing config or start fresh
    existing = _read_or_exit(adapter, path) if Path(path).exists() else {}
    # Only required inputs get a placeholder: a "" for an optional one would
    # override the action's own default, and a key a step requires but another takes
    # as optional is scoped so it cannot shadow that default.
    for key in scaffold_placeholder_keys(rec, specs, existing):
        existing[key] = f"<REQUIRED: {key}>"

    # Compile before writing anything: a refused recipe leaves no half-written config
    workflow = _compile_or_exit(rec, specs, existing)
    adapter.write(path, existing)
    print(f"Updated config: {path}")

    out_path = Path(output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        dump_workflow(workflow, stream=f)
    print(f"Wrote {out_path}")


def inspect(action_ref: str) -> None:
    """Fetch and display an action's input/output contract."""
    try:
        spec = action_spec_from_ref(action_ref)
    except ActionFetchError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Action: {spec.ref}\n")

    if spec.inputs:
        print("Inputs:")
        for inp in spec.inputs.values():
            req = " (required)" if inp.required else ""
            default = f" [default: {inp.default}]" if inp.default else ""
            print(f"  {inp.emitted_name}{req}{default}")
            if inp.description:
                print(f"    {inp.description}")
    else:
        print("Inputs: none")

    print()
    if spec.outputs:
        print("Outputs:")
        for out in spec.outputs.values():
            print(f"  {out.emitted_name}")
            if out.description:
                print(f"    {out.description}")
    else:
        print("Outputs: none")


#: SSOT list of dispatchable commands (``_`` in names becomes ``-`` on the CLI).
COMMANDS = [compile, validate, scaffold, inspect]


def main() -> int:
    """Dispatch a CLI command and return its exit code."""
    return cw.dispatch(COMMANDS)


if __name__ == "__main__":
    raise SystemExit(main())
