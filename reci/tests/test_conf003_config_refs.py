"""CONF003 counts ``${{ config.key }}`` references in the recipe as use."""

from reci.tests._helpers import mk_graph, mk_spec
from reci.validation.rules import run_all_rules

SPECS = {"x/s@v1": mk_spec("x/s@v1", inputs={"python-version": {}})}


def _conf003(recipe, config):
    graph = mk_graph(recipe, SPECS)
    return [f.message for f in run_all_rules(graph, config).findings if f.rule_id == "CONF003"]


def test_a_key_used_in_a_with_value_is_referenced():
    recipe = (
        "on: push\njobs:\n  j:\n    steps:\n"
        "      - {id: s, uses: x/s@v1, with: {python-version: '${{ config.pyver }}'}}\n"
    )
    assert _conf003(recipe, {"pyver": "3.12"}) == []


def test_a_key_used_in_a_run_or_an_if_is_referenced():
    recipe = (
        "on: push\njobs:\n  j:\n    if: config.deploy == 'true'\n    steps:\n"
        "      - {id: r, run: 'echo ${{ config.greeting }}'}\n"
    )
    assert _conf003(recipe, {"deploy": "true", "greeting": "hi"}) == []


def test_a_stray_key_is_still_reported():
    recipe = "on: push\njobs:\n  j:\n    steps:\n      - {id: r, run: echo}\n"
    assert _conf003(recipe, {"stray": 1}) == [
        "Config key 'stray' is not referenced by any action input."
    ]
