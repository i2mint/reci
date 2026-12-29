"""Where an action's contract is read from: disk, GitHub (with or without a token), the
copies kept from earlier runs; and container images, which have none."""

import logging

import httpx
import pytest

from reci import __main__ as cli
from reci.action_spec import (
    ActionFetchError,
    action_cache_dir,
    action_spec_from_ref,
    fetch_action_yml,
)
from reci.recipe import parse_recipe_string

ACTION = "name: a\ninputs: {size: {required: true}}\noutputs: {box: {}}\nruns: {using: composite, steps: []}\n"
SHA = "0123456789abcdef0123456789abcdef01234567"


class GitHub:
    """``httpx.get`` for a GitHub that holds ``files`` (url: text or status)."""

    def __init__(self, files=(), *, private=False):
        self.files, self.private, self.asked, self.down = dict(files), private, [], False

    def __call__(self, url, *, follow_redirects, timeout, headers=None):
        token = (headers or {}).get("Authorization")
        self.asked.append((url.rsplit("/", 1)[-1], token))
        if self.down:
            raise httpx.ConnectError("no network")
        found = self.files.get(url, 404)
        if self.private and not token:
            found = 404
        if isinstance(found, int):
            return httpx.Response(found)
        return httpx.Response(200, text=found)


def url(ref_path, name="action.yml"):
    return f"https://raw.githubusercontent.com/{ref_path}/{name}"


@pytest.fixture
def github(monkeypatch):
    hub = GitHub({url("acme/tools/v1/build"): ACTION, url(f"acme/tools/{SHA}/build"): ACTION})
    monkeypatch.setattr(httpx, "get", hub)
    return hub


# ------------------------------------------------------------------ GitHub and tokens


def test_a_public_action_is_read_without_the_token(github, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t0k")
    assert action_spec_from_ref("acme/tools/build@v1").inputs["size"].required
    assert github.asked == [("action.yml", None)]


@pytest.mark.parametrize("var", ["GH_TOKEN", "GITHUB_TOKEN"])
def test_a_private_action_is_read_with_the_token(github, monkeypatch, var):
    github.private = True
    monkeypatch.setenv(var, "t0k")
    assert "box" in action_spec_from_ref("acme/tools/build@v1").outputs
    assert github.asked == [("action.yml", None), ("action.yml", "Bearer t0k")]


def test_the_token_stays_with_github_on_a_redirect(monkeypatch):
    seen = []

    def answer(request):
        seen.append((request.url.host, "authorization" in request.headers))
        if request.url.host == "raw.githubusercontent.com":
            if "authorization" not in request.headers:
                return httpx.Response(404)
            return httpx.Response(302, headers={"location": "https://elsewhere.example/a"})
        return httpx.Response(200, text=ACTION)

    client = httpx.Client(transport=httpx.MockTransport(answer))
    monkeypatch.setattr(httpx, "get", client.get)
    monkeypatch.setenv("GH_TOKEN", "t0k")
    fetch_action_yml("acme/tools/build@v1")
    assert seen[-2:] == [("raw.githubusercontent.com", True), ("elsewhere.example", False)]


def test_a_missing_action_says_how_to_reach_a_private_one(github):
    with pytest.raises(ActionFetchError, match="GH_TOKEN"):
        fetch_action_yml("acme/tools/nope@v1")


# ------------------------------------------------------------------ copies kept


def test_a_full_commit_is_fetched_once(github):
    for _ in range(2):
        action_spec_from_ref(f"acme/tools/build@{SHA}")
    assert len(github.asked) == 1


def test_a_tag_is_fetched_again_and_a_new_text_is_used(github):
    action_spec_from_ref("acme/tools/build@v1")
    github.files[url("acme/tools/v1/build")] = "inputs: {colour: {}}\n"
    assert list(action_spec_from_ref("acme/tools/build@v1").inputs) == ["colour"]


@pytest.mark.parametrize("fault", ["down", 503, 429])
def test_the_last_copy_serves_when_github_is_not_reached(github, caplog, fault):
    action_spec_from_ref("acme/tools/build@v1")
    if fault == "down":
        github.down = True
    else:
        github.files[url("acme/tools/v1/build")] = fault
    with caplog.at_level(logging.WARNING):
        assert "size" in action_spec_from_ref("acme/tools/build@v1").inputs
    assert "acme/tools/build@v1" in caplog.text
    with pytest.raises(ActionFetchError):  # another ref has no copy
        action_spec_from_ref("acme/tools/build@v2")


def test_an_action_that_is_gone_is_not_served_from_the_copy(github):
    action_spec_from_ref("acme/tools/build@v1")
    del github.files[url("acme/tools/v1/build")]
    with pytest.raises(ActionFetchError, match="Could not fetch"):
        action_spec_from_ref("acme/tools/build@v1")


def test_a_cache_that_cannot_be_written_does_not_stop_the_fetch(github, monkeypatch, tmp_path):
    (tmp_path / "a-file").write_text("")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "a-file"))
    assert action_spec_from_ref("acme/tools/build@v1").composite


@pytest.mark.parametrize("text", ["[1, 2]", "a: [", ""])
def test_a_file_that_is_no_action_is_an_error_and_not_kept(github, text):
    github.files[url("acme/tools/v1/build")] = text
    with pytest.raises(ActionFetchError):
        action_spec_from_ref("acme/tools/build@v1")
    assert not action_cache_dir().exists()


# ------------------------------------------------------------------ local and docker

RECIPE = """\
on: push
jobs:
  t:
    steps:
      - uses: ./.github/actions/pack
        with: {size: "3"}
      - uses: docker://alpine:3.20
        with: {args: echo hello}
      - {id: last, uses: ./use, bind: {what: box}}
"""


@pytest.fixture
def project(tmp_path, monkeypatch, github):
    """A repository with two actions of its own, seen from another folder."""
    repo = tmp_path / "repo"
    for name, text in {
        ".git/HEAD": "",
        ".github/actions/pack/action.yml": ACTION,
        "use/action.yaml": "inputs: {what: {required: true}}\n",
        "ci/recipe.yml": RECIPE,
    }.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path / "elsewhere")
    return repo


def test_a_recipe_with_local_and_docker_steps_compiles(project, github):
    out = project / "ci.yml"
    cli.compile(str(project / "ci" / "recipe.yml"), output=str(out))
    text = out.read_text()
    assert "uses: ./.github/actions/pack" in text and "uses: docker://alpine:3.20" in text
    assert "what: '${{ steps.pack.outputs.box }}'" in text  # wired by its contract
    assert "id: alpine_3_20" in text  # an id GitHub accepts
    assert github.asked == []


def test_a_local_action_that_is_not_there_names_the_files(project, capsys):
    (project / "use" / "action.yaml").rename(project / "use" / "other.yaml")
    with pytest.raises(SystemExit):
        cli.validate(recipe=str(project / "ci" / "recipe.yml"))
    cap = capsys.readouterr()
    assert "local action './use'" in cap.err and "action.yaml" in cap.err
    assert cap.out.count("ACT002") == 1  # not for the image, which has no contract


def test_the_contract_of_a_local_action_is_checked(project, capsys):
    (project / "ci" / "recipe.yml").write_text(
        "on: push\njobs:\n  t:\n    steps: [{uses: ./.github/actions/pack}]\n"
    )
    with pytest.raises(SystemExit):
        cli.validate(recipe=str(project / "ci" / "recipe.yml"))
    assert "size" in capsys.readouterr().out


def test_inspect_ends_cleanly_when_there_is_nothing_to_show(github, capsys):
    for ref in ("docker://alpine", "./nowhere", "acme/none@v1"):
        with pytest.raises(SystemExit) as e:
            cli.inspect(ref)
        assert e.value.code == 1 and ref in capsys.readouterr().err


@pytest.mark.parametrize(
    "uses, step_id",
    [
        ("docker://alpine", "alpine"),
        ("docker://ghcr.io/acme/box@sha256:ab", "box"),
        ("docker://acme/7zip:1", "step_0"),
        ("./", "step_0"),
        ("./tools/run-it/", "run_it"),
        ("actions/checkout@v4", "checkout"),
    ],
)
def test_the_id_of_a_step_without_one(uses, step_id):
    text = f"on: push\njobs:\n  t:\n    steps: [{{uses: '{uses}'}}]\n"
    recipe = parse_recipe_string(text)
    assert recipe.jobs["t"].steps[0].id == step_id


def test_a_docker_ref_without_an_image_is_refused(project, capsys):
    (project / "ci" / "recipe.yml").write_text(
        "on: push\njobs:\n  t:\n    steps: [{uses: 'docker://'}]\n"
    )
    with pytest.raises(SystemExit):
        cli.validate(recipe=str(project / "ci" / "recipe.yml"))
    assert "ACT002" in capsys.readouterr().out
