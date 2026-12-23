"""Compiler — recipe + action specs + config → GitHub Actions workflow YAML.

The compiler resolves data-flow wiring using a five-level precedence, injects
a ``setup`` job that exports config values as job outputs, auto-generates the
cross-job output forwarding ceremony, and adds ``needs:`` edges from data-flow
dependencies.
"""

from __future__ import annotations

import shlex
from typing import Any

from ruamel.yaml.scalarbool import ScalarBoolean

from reci.action_spec import ActionSpec, normalize_name, action_local_name
from reci.recipe import Recipe, StepSpec, JobSpec
from reci.recipe_checks import (
    as_expression,
    find_recipe_problems,
    serialize_config_value,
    sub_config_refs,
)
from reci.graph import RecipeGraph, ActionNode, CrossJobEdge, find_cycle

# ---------------------------------------------------------------------------
# Config reference rewriting
# ---------------------------------------------------------------------------


def _rewrite_config_refs(value: str) -> str:
    r"""Replace ``${{ config.X }}`` with ``${{ needs.setup.outputs.X }}``.

    >>> _rewrite_config_refs('${{ config.python_versions }}')
    '${{ needs.setup.outputs.python_versions }}'
    """
    return sub_config_refs(value, lambda m: f"needs.setup.outputs.{m.group(1)}")


def _rewrite_if(value: str) -> str:
    """:func:`_rewrite_config_refs` for an ``if:``, an expression even without ``${{ }}``.

    >>> _rewrite_if("config.flag == 'true'")
    "needs.setup.outputs.flag == 'true'"
    >>> _rewrite_if("always()")
    'always()'
    """
    wrapped = as_expression(value)
    rewritten = _rewrite_config_refs(wrapped)
    if rewritten == wrapped:
        return value
    return rewritten if "${{" in value else rewritten[len("${{ ") : -len(" }}")]


def _rewrite_all_config_refs(obj: Any) -> Any:
    """Recursively rewrite config references in strings, dicts, and lists.

    Also returns plain Python values for the YAML loader's anchored scalars, so
    the output carries no anchor whose alias was rewritten away.
    """
    if isinstance(obj, str):
        return _rewrite_config_refs(obj)
    if isinstance(obj, dict):
        return {k: _rewrite_all_config_refs(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_rewrite_all_config_refs(v) for v in obj]
    if isinstance(obj, (bool, ScalarBoolean)):
        return bool(obj)
    if isinstance(obj, int):
        return int(obj)
    if isinstance(obj, float):
        return float(obj)
    return obj


# ---------------------------------------------------------------------------
# Setup job generation
# ---------------------------------------------------------------------------


_OUTPUT_DELIMITER = "RECI_EOF"


def _output_command(key: str, serialized: str) -> str:
    r"""Shell command appending one ``key``/value pair to ``$GITHUB_OUTPUT``.

    The value is passed through ``printf '%s'`` as a single-quoted shell word, so
    quotes, ``$VAR`` and backticks arrive verbatim.  A value with a newline uses
    the ``key<<DELIM`` multiline form (the delimiter is lengthened until it does
    not occur in the value).
    """
    if "\n" not in serialized:
        return f"printf '%s=%s\\n' {shlex.quote(key)} {shlex.quote(serialized)}"
    delimiter = _OUTPUT_DELIMITER
    while delimiter in serialized:
        delimiter += "_"
    return (
        f"printf '%s<<%s\\n%s\\n%s\\n' "
        f"{shlex.quote(key)} {delimiter} {shlex.quote(serialized)} {delimiter}"
    )


def _build_setup_job(config: dict[str, Any]) -> dict:
    """Generate the setup job that exports config values as job outputs."""
    lines: list[str] = []
    outputs: dict[str, str] = {}

    for key, value in config.items():
        lines.append("  " + _output_command(key, serialize_config_value(value)))
        outputs[key] = f"${{{{ steps.config.outputs.{key} }}}}"

    # One grouped, quoted redirect: shellcheck-clean (SC2086, SC2129).  Values are
    # single-quoted and meant literally, so the "this won't expand" hints do not
    # apply: `$`/backtick (SC2016), leading `~` (SC2088), trailing `\` (SC1003).
    header = "# shellcheck disable=SC2016,SC2088,SC1003\n"
    run_script = (
        header + "{\n" + "\n".join(lines) + '\n} >> "$GITHUB_OUTPUT"'
        if lines
        else 'echo "No config values"'
    )

    return {
        "name": "Setup",
        "runs-on": "ubuntu-latest",
        "outputs": outputs,
        "steps": [
            {
                "name": "Export config",
                "id": "config",
                "run": run_script,
            }
        ],
    }


# ---------------------------------------------------------------------------
# Step building
# ---------------------------------------------------------------------------


def _declared_with_keys(
    step: StepSpec, action_spec: ActionSpec | None
) -> dict[str, str]:
    """``{recipe key: key to emit}`` for the explicit ``with:`` of *step*.

    Matching is normalized (``root_dir`` satisfies input ``root-dir``) but GitHub
    only maps the declared spelling, so a key that names a declared input is
    rewritten to it; other keys are left as written.  Two keys naming the same
    input would collapse into one and silently drop a value, so that is refused.
    """
    emitted = {k: k for k in step.with_}
    if action_spec is None:
        return emitted
    by_input: dict[str, list[str]] = {}
    for key in step.with_:
        spec = action_spec.inputs.get(normalize_name(key))
        if spec is not None:
            emitted[key] = spec.emitted_name
            by_input.setdefault(spec.name, []).append(key)
    for name, keys in by_input.items():
        if len(keys) > 1:
            raise CompilationError(
                f"Step '{step.id}': with: keys {keys} all name input "
                f"'{action_spec.inputs[name].emitted_name}'; write it once."
            )
    return emitted


def _build_step(step: StepSpec, *, action_spec: ActionSpec | None = None) -> dict:
    """Convert a StepSpec to a GitHub Actions step dict.

    In Phase 1 this passes through ``with:`` values verbatim (after
    config ref rewriting).  Auto-wiring is layered on in Phase 2.
    """
    d: dict[str, Any] = {}
    if step.name:
        d["name"] = _rewrite_config_refs(step.name)
    d["id"] = step.id

    if step.uses:
        d["uses"] = step.uses
    if step.run:
        d["run"] = _rewrite_config_refs(step.run)
    if step.if_:
        d["if"] = _rewrite_if(step.if_)
    if step.with_:
        keys = _declared_with_keys(step, action_spec)
        d["with"] = {keys[k]: _rewrite_config_refs(v) for k, v in step.with_.items()}
    if step.env:
        d["env"] = {k: _rewrite_config_refs(v) for k, v in step.env.items()}
    if step.continue_on_error:
        d["continue-on-error"] = _continue_on_error_value(step.continue_on_error)
    d.update(_rewrite_all_config_refs(step.extra))

    return d


# ---------------------------------------------------------------------------
# Job building
# ---------------------------------------------------------------------------


def _continue_on_error_value(value: bool | str) -> bool | str:
    """``continue-on-error`` as emitted: ``true``, or an expression with config refs."""
    return _rewrite_config_refs(value) if isinstance(value, str) else True


def _build_job(
    job_spec: JobSpec,
    *,
    action_specs: dict[str, ActionSpec],
    config: dict[str, Any],
    graph: RecipeGraph,
    cross_job_edges: list[CrossJobEdge] | None = None,
    wired_inputs: dict[str, dict[str, str]] | None = None,
    has_setup: bool = True,
) -> dict:
    """Convert a JobSpec to a GitHub Actions job dict.

    *has_setup*: whether the workflow has a ``setup`` job to depend on.
    """
    d: dict[str, Any] = {}

    if job_spec.if_:
        d["if"] = _rewrite_if(job_spec.if_)
    d["runs-on"] = _rewrite_all_config_refs(job_spec.runs_on)

    # needs: explicit + setup + data-flow driven
    needs = list(job_spec.needs)
    if has_setup and "setup" not in needs:
        needs.insert(0, "setup")
    # Add cross-job needs
    if cross_job_edges:
        for edge in cross_job_edges:
            if edge.target_job == job_spec.id and edge.source_job not in needs:
                needs.append(edge.source_job)
    if needs:
        d["needs"] = needs

    if job_spec.strategy:
        d["strategy"] = _rewrite_all_config_refs(job_spec.strategy)
    if job_spec.permissions:
        d["permissions"] = _rewrite_all_config_refs(job_spec.permissions)
    if job_spec.continue_on_error:
        d["continue-on-error"] = _continue_on_error_value(job_spec.continue_on_error)
    if job_spec.env:
        d["env"] = {k: _rewrite_config_refs(v) for k, v in job_spec.env.items()}
    extra = _rewrite_all_config_refs(job_spec.extra)
    d.update({k: v for k, v in extra.items() if k != "outputs"})

    # Job-level outputs: those the recipe declares, plus cross-job forwarding
    job_outputs = dict(extra.get("outputs") or {})
    if cross_job_edges:
        forwarded = _build_job_outputs(
            job_spec.id, graph.job_nodes(job_spec.id), cross_job_edges
        )
        declared = {k.casefold(): (k, v) for k, v in job_outputs.items()}
        clash = sorted(
            k
            for k, v in forwarded.items()
            if k.casefold() in declared
            and (declared[k.casefold()][0] != k or declared[k.casefold()][1] != v)
        )
        if clash:
            raise CompilationError(
                f"Job '{job_spec.id}' declares outputs {clash} that the compiler "
                f"also generates to forward them to other jobs; rename one."
            )
        job_outputs.update(forwarded)
    if job_outputs:
        d["outputs"] = job_outputs

    # Steps
    steps: list[dict] = []
    for step_spec in job_spec.steps:
        spec = action_specs.get(step_spec.uses) if step_spec.uses else None
        step_dict = _build_step(step_spec, action_spec=spec)

        # Apply wired inputs (from Phase 2+)
        node_key = f"{job_spec.id}.{step_spec.id}"
        if wired_inputs and node_key in wired_inputs:
            wired = wired_inputs[node_key]
            existing_with = step_dict.get("with", {})
            # Wired inputs fill in gaps; explicit with: takes precedence
            merged = {**wired, **existing_with}
            if merged:
                step_dict["with"] = merged

        steps.append(step_dict)

    d["steps"] = steps
    return d


# ---------------------------------------------------------------------------
# Cross-job output forwarding (Phase 5)
# ---------------------------------------------------------------------------


def _build_job_outputs(
    job_id: str,
    nodes: list[ActionNode],
    cross_job_edges: list[CrossJobEdge],
) -> dict[str, str]:
    """Auto-generate job-level outputs for cross-job consumption."""
    outputs: dict[str, str] = {}
    for edge in cross_job_edges:
        if edge.source_job == job_id:
            output_key = edge.source_output
            outputs[output_key] = (
                f"${{{{ steps.{edge.source_step_id}.outputs.{edge.source_output} }}}}"
            )
    return outputs


# ---------------------------------------------------------------------------
# Data-flow wiring (Phase 2)
# ---------------------------------------------------------------------------


def _resolve_config_key(
    input_name: str,
    ref: str | None,
    config: dict[str, Any],
) -> str | None:
    """Find a config key for an action input.

    Checks scoped ``action_local_name__input_name`` first, then shared
    ``input_name``.  Returns the config key name or ``None``.
    """
    if ref:
        local = action_local_name(ref)
        scoped = f"{local}__{input_name}"
        if scoped in config:
            return scoped
    if input_name in config:
        return input_name
    return None


def _wire_step_inputs(
    node: ActionNode,
    *,
    upstream_outputs: dict[str, tuple[str, str]],
    cross_job_sources: dict[str, tuple[str, str]] | None = None,
    config: dict[str, Any],
) -> dict[str, str]:
    """Resolve each input using the five-level precedence.

    Returns a dict of ``{original_input_name: expression}`` for the ``with:``
    block.  Only includes inputs that need wiring (levels 2 and 3); level 1
    (explicit) is handled by the recipe's ``with_:``, and level 4 (defaults)
    means we omit.

    *upstream_outputs*: ``{normalized_output_name: (outputs_path, output_name)}``
    where *outputs_path* is the context holding the output: ``steps.<id>.outputs``
    for a step in the same job, ``needs.<job>.outputs`` for another job.

    *cross_job_sources*: ``{normalized input name: (outputs_path, output_name)}``
    for the inputs of this step fed by another job's output.  Keyed by the
    target input (not the output name) so one input's edge never feeds a
    different input that happens to search for the same name.
    """
    cross_job_sources = cross_job_sources or {}
    wired: dict[str, str] = {}
    specs = node.input_specs

    for norm_name, input_spec in specs.items():
        # Level 1: explicit with: — already in the recipe, skip
        if norm_name in {normalize_name(k) for k in node.with_}:
            continue

        # Check bind mapping: if input is renamed, search for the bind target
        search_name = node.bind.get(norm_name, norm_name)

        # Level 2: upstream output name match
        if search_name in upstream_outputs:
            outputs_path, out_name = upstream_outputs[search_name]
            wired[input_spec.emitted_name] = f"${{{{ {outputs_path}.{out_name} }}}}"
            continue

        # Another job's output.  Placed before config only because
        # detect_cross_job_edges never makes an edge for an input config supplies.
        if norm_name in cross_job_sources:
            outputs_path, out_name = cross_job_sources[norm_name]
            wired[input_spec.emitted_name] = f"${{{{ {outputs_path}.{out_name} }}}}"
            continue

        # Level 3: config (scoped then shared)
        config_key = _resolve_config_key(norm_name, node.ref, config)
        if config_key is not None:
            wired[input_spec.emitted_name] = (
                f"${{{{ needs.setup.outputs.{config_key} }}}}"
            )
            continue

        # Level 4: default exists → omit (GitHub Actions uses the default)
        # Level 5: required + no source → skip here, caught by validation

    return wired


def _build_upstream_outputs(
    graph: RecipeGraph,
    job_id: str,
    *,
    up_to_key: str,
) -> dict[str, tuple[str, str]]:
    """Collect all output names from steps preceding *up_to_key* in the same job.

    Returns ``{normalized_name: (outputs_path, spelling)}`` with
    *outputs_path* ``steps.<step_id>.outputs`` and *spelling* the output id as
    the action declares it (GitHub does not equate ``_`` and ``-``).
    Nearest predecessor wins (later entries overwrite earlier).
    """
    outputs: dict[str, tuple[str, str]] = {}
    for node in graph.job_nodes(job_id):
        if node.key == up_to_key:
            break
        for name, spelling in node.output_spellings.items():
            outputs[name] = (f"steps.{node.step_id}.outputs", spelling)
    return outputs


# ---------------------------------------------------------------------------
# Cross-job edge detection (Phase 5)
# ---------------------------------------------------------------------------


def detect_cross_job_edges(
    graph: RecipeGraph,
    config: dict[str, Any],
) -> list[CrossJobEdge]:
    """Find data-flow edges between steps in different jobs.

    Public: the validation rules use the same detection as the compiler.
    """
    edges: list[CrossJobEdge] = []

    # Build a map of all outputs per job
    job_outputs: dict[str, dict[str, tuple[str, str]]] = {}
    for job_id in graph.job_ids():
        outs: dict[str, tuple[str, str]] = {}
        for node in graph.job_nodes(job_id):
            for name, spelling in node.output_spellings.items():
                outs[name] = (node.step_id, spelling)
        job_outputs[job_id] = outs

    for job_id in graph.job_ids():
        for node in graph.job_nodes(job_id):
            for norm_name, input_spec in node.input_specs.items():
                # Skip if already wired explicitly or from intra-job output
                if norm_name in {normalize_name(k) for k in node.with_}:
                    continue
                # Another job's output feeds only a required input or one that
                # ``bind:`` names: an optional input that merely shares a name with
                # an output (``ref`` of actions/checkout) is left to its default.
                if not input_spec.required and norm_name not in node.bind:
                    continue
                search_name = node.bind.get(norm_name, norm_name)

                # Check intra-job first
                intra = _build_upstream_outputs(graph, job_id, up_to_key=node.key)
                if search_name in intra:
                    continue

                # Check config
                if _resolve_config_key(norm_name, node.ref, config) is not None:
                    continue

                # Search other jobs: the first producer in recipe order wins
                producers = [
                    other_job_id
                    for other_job_id, other_outs in job_outputs.items()
                    if other_job_id != job_id and search_name in other_outs
                ]
                if producers:
                    src_step_id, src_output = job_outputs[producers[0]][search_name]
                    edges.append(
                        CrossJobEdge(
                            source_job=producers[0],
                            source_step_id=src_step_id,
                            source_output=src_output,
                            target_job=job_id,
                            target_step_id=node.step_id,
                            target_input=norm_name,
                            alternatives=tuple(producers[1:]),
                        )
                    )

    return edges


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


class CompilationError(Exception):
    """Raised when compilation fails."""


def describe_cycle_edges(cycle: list[str], edges: list[CrossJobEdge]) -> list[str]:
    """The data-flow reads that justify each ``consumer -> producer`` hop of *cycle*."""
    hops = set(zip(cycle, cycle[1:]))
    return [
        f"'{e.target_job}.{e.target_step_id}' reads '{e.source_output}' "
        f"from '{e.source_job}.{e.source_step_id}'"
        for e in edges
        if (e.target_job, e.source_job) in hops
    ]


def _raise_on_needs_cycle(jobs: dict[str, dict], edges: list[CrossJobEdge]) -> None:
    """GitHub rejects a workflow whose jobs ``needs:`` each other in a loop."""
    cycle = find_cycle({job_id: job.get("needs", []) for job_id, job in jobs.items()})
    if cycle:
        reasons = describe_cycle_edges(cycle, edges)
        raise CompilationError(
            f"The jobs' needs form a cycle: {' -> '.join(cycle)}"
            + (f" (data flow: {'; '.join(reasons)})" if reasons else "")
        )


def compile_recipe(
    recipe: Recipe,
    action_specs: dict[str, ActionSpec],
    *,
    config: dict[str, Any] | None = None,
) -> dict:
    """Compile a recipe into a GitHub Actions workflow dict.

    Parameters
    ----------
    recipe:
        Parsed recipe.
    action_specs:
        Action specs keyed by ref string.
    config:
        Flat config dict (optional).  If non-empty, a ``setup`` job is
        injected, jobs depend on it, and config references are wired.
        Cross-job data-flow wiring happens either way.
    """
    config = config or {}
    problems = find_recipe_problems(recipe, config)
    if problems:
        raise CompilationError(
            "The recipe cannot be compiled:\n"
            + "\n".join(f"  [{p.rule_id}] {p.message}" for p in problems)
        )
    graph = RecipeGraph.from_recipe(recipe, action_specs)

    # Detect cross-job edges (independent of config: data flow between jobs
    # exists whether or not any config was supplied)
    cross_job_edges = detect_cross_job_edges(graph, config)

    # Compute wired inputs for all nodes
    all_wired: dict[str, dict[str, str]] = {}
    for job_id in graph.job_ids():
        for node in graph.job_nodes(job_id):
            upstream = _build_upstream_outputs(graph, job_id, up_to_key=node.key)

            cross_job_sources = {
                edge.target_input: (
                    f"needs.{edge.source_job}.outputs",  # job-level outputs
                    edge.source_output,
                )
                for edge in cross_job_edges
                if edge.target_job == job_id and edge.target_step_id == node.step_id
            }

            wired = _wire_step_inputs(
                node,
                upstream_outputs=upstream,
                cross_job_sources=cross_job_sources,
                config=config,
            )
            if wired:
                all_wired[node.key] = wired

    # Build workflow
    workflow: dict[str, Any] = {}
    workflow["name"] = recipe.name or "CI"
    workflow["on"] = recipe.on

    if recipe.env:
        workflow["env"] = recipe.env
    if recipe.defaults:
        workflow["defaults"] = _rewrite_all_config_refs(recipe.defaults)
    workflow.update(_rewrite_all_config_refs(recipe.extra))

    jobs: dict[str, Any] = {}

    # Setup job (always present when config is provided)
    if config:
        jobs["setup"] = _build_setup_job(config)

    # Recipe jobs
    for job_id, job_spec in recipe.jobs.items():
        jobs[job_id] = _build_job(
            job_spec,
            action_specs=action_specs,
            config=config,
            graph=graph,
            cross_job_edges=cross_job_edges,
            wired_inputs=all_wired,
            has_setup=bool(config),
        )

    _raise_on_needs_cycle(jobs, cross_job_edges)
    workflow["jobs"] = jobs
    return workflow
