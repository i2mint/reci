"""Where an action's contract is read from: disk, GitHub (with or without a token), the
copies kept from earlier runs; and container images, which have none."""

import logging
import os
import stat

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


MALFORMED = ["[1, 2]", "a: [", "", "inputs: [size]", "inputs: {size: text}", "inputs: {1: {}}",
             "outputs: box"]  # fmt: skip


@pytest.mark.parametrize("text", MALFORMED)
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
        ("acme/build.tool@v1", "build.tool"),  # as before; GitHub wants an id: for these
        ("acme/7zip@v1", "7zip"),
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


@pytest.mark.parametrize("text", [*(t.encode() for t in MALFORMED), "name: é".encode("latin-1")])
def test_a_malformed_local_action_is_a_finding(project, capsys, text):
    (project / "use" / "action.yaml").write_bytes(text)
    with pytest.raises(SystemExit):
        cli.validate(recipe=str(project / "ci" / "recipe.yml"))
    cap = capsys.readouterr()
    assert cap.out.count("ACT002") == 1 and "action.yaml" in cap.err


def _validate(project, capsys, *steps):
    text = "on: push\njobs:\n  t:\n    steps:\n" + "".join(f"      - {s}\n" for s in steps)
    (project / "ci" / "recipe.yml").write_text(text)
    with pytest.raises(SystemExit):
        cli.validate(recipe=str(project / "ci" / "recipe.yml"))
    return capsys.readouterr().out


@pytest.mark.parametrize(
    "uses", [".", "../use", "..", "docker:///", "docker://a b", "docker:// ", "nope", "//x"]
)
def test_what_github_does_not_take_is_refused(project, capsys, uses):
    (project / "action.yml").write_text(ACTION)
    assert "ACT002" in _validate(project, capsys, f"{{uses: '{uses}'}}")


def test_a_bind_on_an_image_is_refused(project, capsys):
    out = _validate(project, capsys, "{id: p, uses: ./.github/actions/pack, with: {size: '3'}}",
                    "{uses: docker://alpine, bind: {args: box}}")  # fmt: skip
    assert "ACT004" in out and "ACT002" not in out


def test_scaffold_refuses_a_bind_on_an_image_too(project, capsys):
    recipe = project / "ci" / "recipe.yml"
    recipe.write_text(
        "on: push\njobs:\n  t:\n    steps: [{uses: docker://alpine, bind: {args: box}}]\n"
    )
    config, out = project / "ci.toml", project / "ci.yml"
    with pytest.raises(SystemExit):
        cli.scaffold(str(recipe), output=str(out), config_path=str(config))
    assert "ACT004" in capsys.readouterr().err
    assert not out.exists() and not config.exists()


@pytest.mark.parametrize("command", [cli.compile, cli.scaffold])
def test_local_actions_are_those_of_the_repository_of_the_workflow(project, command):
    other = project.parent / "other"  # holds the recipe, and a "use" of its own
    for name, text in {
        ".git/HEAD": "",
        "use/action.yml": "inputs: {other: {required: true}}\n",
        "recipe.yml": "on: push\njobs:\n  t:\n    steps: [{uses: ./use}]\n",
        "ci.toml": '[tool.ci]\nwhat = "a"\nother = "b"\n',
    }.items():
        (other / name).parent.mkdir(parents=True, exist_ok=True)
        (other / name).write_text(text)
    out = project / "ci.yml"
    command(str(other / "recipe.yml"), output=str(out), config_path=str(other / "ci.toml"))
    text = out.read_text()
    assert "needs.setup.outputs.what" in text and "needs.setup.outputs.other" not in text


@pytest.mark.parametrize(
    "text", ["inputs:\noutputs:\nruns: {}\n", "inputs: {what: }\noutputs: {box: }\n"]
)
def test_an_action_may_leave_its_declarations_empty(project, text):
    (project / "use" / "action.yaml").write_text(text)
    spec = action_spec_from_ref("./use", root=project)
    assert list(spec.inputs) == (["what"] if "what" in text else [])


def test_a_path_with_dots_is_in_the_repository_it_leads_to(project, monkeypatch):
    monkeypatch.chdir(project)
    recipe = str(project / "ci" / "recipe.yml")
    assert cli._repo_root("../elsewhere/ci.yml", "../elsewhere/r.yml") == cli.Path(".")
    assert cli._repo_root("../elsewhere/ci.yml", recipe) == project


def test_the_root_is_the_nearest_repository_of_the_workflow(project, monkeypatch):
    inner = project / "sub" / "module"
    (inner / "deep").mkdir(parents=True)
    assert cli._repo_root(str(inner / "deep" / "r.yml")) == project
    (inner / ".git").write_text("gitdir: ../../.git/modules/module")  # a submodule's is a file
    assert cli._repo_root(str(inner / "deep" / "r.yml")) == inner
    assert cli._repo_root(str(project / "ci.yml"), str(inner / "r.yml")) == project
    lone = project.parent / "lone.yml"
    assert cli._repo_root(str(lone), str(inner / "r.yml")) == inner  # a preview elsewhere
    assert str(cli._repo_root(str(lone))) == "."


@pytest.mark.skipif(os.name == "nt", reason="needs symlinks")
def test_a_linked_recipe_counts_where_the_link_is(project):
    (project.parent / "shared.yml").write_text(RECIPE)
    (project / "ci" / "linked.yml").symlink_to(project.parent / "shared.yml")
    cli.validate(recipe=str(project / "ci" / "linked.yml"))


def test_a_config_key_can_name_a_local_action(project):
    (project / "ci" / "recipe.yml").write_text(
        "on: push\njobs:\n  t:\n    steps: [{uses: ./.github/actions/pack/}]\n"
    )
    (project / "ci.toml").write_text('[tool.ci]\npack__size = "3"\n')
    out = project / "ci.yml"
    cli.compile(str(project / "ci" / "recipe.yml"), output=str(out), config_path=str(project / "ci.toml"))
    assert "id: pack" in out.read_text() and "pack__size" in out.read_text()


# ------------------------------------------------------------------ more on tokens and copies


def test_gh_token_goes_first_and_an_unusable_one_is_skipped(github, monkeypatch):
    github.private = True
    monkeypatch.setenv("GITHUB_TOKEN", "second")
    for first, sent in {"first\n": "first", "": "second", "é": "second", "a\nb": "second"}.items():
        monkeypatch.setenv("GH_TOKEN", first)
        action_spec_from_ref("acme/tools/build@v1")
        assert github.asked[-1] == ("action.yml", f"Bearer {sent}")


def test_a_token_that_cannot_read_it_is_named(github, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "t0k")
    with pytest.raises(ActionFetchError, match="the token in GH_TOKEN") as e:
        fetch_action_yml("acme/tools/nope@v1")
    assert "t0k" not in str(e.value)


@pytest.mark.parametrize("answers", [(404, "down"), (429, 404), (503, 401), (404, 503)])
def test_the_copy_serves_unless_every_request_was_answered(github, monkeypatch, answers):
    action_spec_from_ref("acme/tools/build@v1")
    monkeypatch.setenv("GH_TOKEN", "t0k")

    def answer(url, *, headers=None, **kw):
        status = answers[bool(headers)]
        if status == "down":
            raise httpx.ConnectError("no network")
        return httpx.Response(status)

    monkeypatch.setattr(httpx, "get", answer)
    assert "size" in action_spec_from_ref("acme/tools/build@v1").inputs


def test_a_damaged_copy_is_fetched_again(github):
    ref = f"acme/tools/build@{SHA}"
    action_spec_from_ref(ref)
    (kept,) = action_cache_dir().iterdir()
    kept.write_text("")
    assert "size" in action_spec_from_ref(ref).inputs and kept.read_text() == ACTION


def test_a_short_commit_is_no_full_one(github):
    github.files[url(f"acme/tools/{SHA[:7]}/build")] = ACTION
    for _ in range(2):
        action_spec_from_ref(f"acme/tools/build@{SHA[:7]}")
    assert len(github.asked) == 2


@pytest.mark.skipif(os.name == "nt", reason="POSIX modes")
def test_a_copy_is_for_its_owner_only(github):
    action_spec_from_ref("acme/tools/build@v1")
    (kept,) = action_cache_dir().iterdir()
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600
    assert stat.S_IMODE(action_cache_dir().stat().st_mode) == 0o700


def test_a_relative_cache_home_is_ignored(monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", "cache")
    assert action_cache_dir().is_absolute()
