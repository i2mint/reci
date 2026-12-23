"""An optional input is wired from another job only when ``bind:`` names it."""

from reci.compiler import compile_recipe
from reci.recipe import parse_recipe_string
from reci.tests._helpers import mk_spec

# like actions/checkout: an optional input and an output both called ``ref``
CHECKOUT = mk_spec("x/checkout@v1", inputs={"ref": {}}, outputs=["ref"])


def _compile(recipe, specs):
    return compile_recipe(parse_recipe_string(recipe), specs, config={})


def test_two_jobs_that_check_out_do_not_feed_each_other():
    recipe = (
        "on: push\njobs:\n"
        "  a:\n    steps: [{id: co, uses: x/checkout@v1}]\n"
        "  b:\n    steps: [{id: co, uses: x/checkout@v1}]\n"
    )
    wf = _compile(recipe, {"x/checkout@v1": CHECKOUT})
    for job in ("a", "b"):
        assert "needs" not in wf["jobs"][job]
        assert "ref" not in (wf["jobs"][job]["steps"][0].get("with") or {})


def test_an_optional_input_named_in_bind_is_still_wired():
    specs = {
        "x/a@v1": mk_spec("x/a@v1", outputs=["artifact"]),
        "x/b@v1": mk_spec("x/b@v1", inputs={"path": {}}),
    }
    recipe = (
        "on: push\njobs:\n  build:\n    steps: [{id: bld, uses: x/a@v1}]\n"
        "  test:\n    steps: [{id: t, uses: x/b@v1, bind: {path: artifact}}]\n"
    )
    wf = _compile(recipe, specs)
    assert wf["jobs"]["test"]["needs"] == ["build"]
    assert wf["jobs"]["test"]["steps"][0]["with"] == {
        "path": "${{ needs.build.outputs.artifact }}"
    }


def test_config_keys_count_an_unbound_optional_input_as_not_fed():
    from reci.config import collect_required_config_keys

    setup = mk_spec("x/setup@v1", inputs={"python_version": {}}, outputs=["python_version"])
    recipe = (
        "on: push\njobs:\n"
        "  a:\n    steps: [{id: s, uses: x/setup@v1}]\n"
        "  b:\n    steps: [{id: s, uses: x/setup@v1}]\n"
    )
    keys = collect_required_config_keys(
        parse_recipe_string(recipe), {"x/setup@v1": setup}
    )
    assert keys == {"python_version": False}  # optional: offered, not required
