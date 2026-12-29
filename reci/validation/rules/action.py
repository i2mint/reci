"""Action metadata validation rules (ACT002, ACT004)."""

from __future__ import annotations

from typing import Any, Iterable

from reci.action_spec import action_kind
from reci.validation.report import Finding, Severity
from reci.validation.rules import register_rule


@register_rule("ACT002")
def check_action_not_found(graph, config: dict[str, Any]) -> Iterable[Finding]:
    """Referenced action has no ActionSpec (could not be fetched or parsed).

    A ``docker://`` step never has one: an image declares no inputs or outputs.
    """
    for node in graph.nodes():
        if node.ref and node.action_spec is None and action_kind(node.ref) != "docker":
            yield Finding(
                rule_id="ACT002",
                severity=Severity.ERROR,
                message=(
                    f"Action '{node.ref}' referenced by '{node.key}' "
                    f"could not be resolved. No action spec available."
                ),
                location=node.key,
            )


@register_rule("ACT004")
def check_bind_on_image(graph, config: dict[str, Any]) -> Iterable[Finding]:
    """``bind:`` on a ``docker://`` step, which declares no inputs to bind."""
    for node in graph.nodes():
        if node.ref and node.bind and action_kind(node.ref) == "docker":
            yield Finding(
                rule_id="ACT004",
                severity=Severity.ERROR,
                message=(
                    f"'{node.key}' runs the image '{node.ref}', which declares no inputs, "
                    "so 'bind:' does nothing. Pass a value with 'with:' instead, such as "
                    "args: ${{ steps.<id>.outputs.<name> }}"
                ),
                location=node.key,
            )
