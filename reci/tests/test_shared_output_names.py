"""Two steps of a job may share an output name: it is a warning, not a stop."""

from reci.tests._helpers import mk_graph, mk_spec

SPECS = {  # like actions/setup-python and actions/cache: both output cache-hit
    "x/setup@v1": mk_spec("x/setup@v1", outputs=["cache-hit", "python-version"]),
    "x/cache@v1": mk_spec("x/cache@v1", outputs=["cache-hit"]),
}
RECIPE = (
    "on: push\njobs:\n  j:\n    steps:\n"
    "      - {id: py, uses: x/setup@v1}\n      - {id: c, uses: x/cache@v1}\n"
)


def test_a_job_with_setup_python_and_cache_validates_without_errors():
    report = mk_graph(RECIPE, SPECS).validate({})
    assert not report.has_errors, [f.message for f in report.findings]
    assert any(f.rule_id == "DAG002" for f in report.findings)  # still said

