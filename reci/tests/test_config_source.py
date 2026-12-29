"""Which config file is read, and that the command says so."""

import json

import pytest

from reci import __main__ as cli
from reci.adapters import adapter_for_file, detect_adapter, get_adapter
from reci.tests._helpers import mk_spec

RECIPE = "on: push\njobs:\n  t:\n    steps: [{id: b, uses: x/build@v1}]\n"


@pytest.fixture
def project(tmp_path, monkeypatch):
    spec = mk_spec("x/build@v1", inputs={"node_version": {"required": True}})
    monkeypatch.setattr(cli, "action_spec_from_ref", lambda ref: spec)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "recipe.yml").write_text(RECIPE)
    return tmp_path


def _package_json(folder, **ci):
    (folder / "package.json").write_text(json.dumps({"name": "p", "ci": ci}))


def test_a_package_json_project_is_read_without_an_option(project, capsys):
    _package_json(project, node_version="22")
    cli.compile("recipe.yml", output="ci.yml")
    assert "config: package.json" in capsys.readouterr().err
    assert "needs.setup.outputs.node_version" in (project / "ci.yml").read_text()


def test_the_option_wins_over_the_files_found(project, capsys):
    _package_json(project, node_version="22")
    (project / "pyproject.toml").write_text('[tool.ci]\nnode_version = "20"\n')
    assert cli._load_config() == {"node_version": "20"}
    assert cli._load_config(config_adapter="package-json") == {"node_version": "22"}
    assert cli._load_config(config_path="package.json") == {"node_version": "22"}
    assert "config: package.json" in capsys.readouterr().err


def test_a_named_file_that_is_missing_is_said(project, capsys):
    assert cli._load_config(config_path="typo.toml") == {}
    assert "warning: no config file typo.toml" in capsys.readouterr().err
    assert cli._load_config() == {}  # none named, none there: pyproject.toml is expected
    err = capsys.readouterr().err
    assert "no config file pyproject.toml" in err and "warning" not in err


def test_scaffold_writes_into_the_file_the_project_has(project):
    _package_json(project)
    cli.scaffold("recipe.yml", output="ci.yml")
    config = json.loads((project / "package.json").read_text())
    assert config["ci"] == {"node_version": "<REQUIRED: node_version>"}
    assert not (project / "pyproject.toml").exists()


@pytest.mark.parametrize(
    "path, name",
    [("a/pyproject.toml", "pyproject"), ("x.yml", "yaml"), ("package.json", "package-json")],
)
def test_the_adapter_of_a_file(path, name):
    assert type(adapter_for_file(path)) is type(get_adapter(name))


@pytest.mark.parametrize("text", ["{", '{"ci": "npm test"}', '{"ci": true}', "[]"])
def test_a_package_json_that_is_not_for_reci_is_passed_over(project, text, capsys):
    (project / "package.json").write_text(text)
    assert detect_adapter(".") is None
    assert cli._load_config() == {}
    (project / ".ci.yml").write_text("node_version: '22'\n")
    assert cli._load_config() == {"node_version": "22"}
    capsys.readouterr()
    with pytest.raises(SystemExit) as e:  # but named, it is an error, in one line
        cli._load_config(config_path="package.json")
    assert e.value.code == 1
    assert "error: cannot read the config file package.json" in capsys.readouterr().err
    assert (project / "package.json").read_text() == text


def test_a_package_json_without_ci_comes_after_a_ci_yml(project):
    (project / "package.json").write_text('{"name": "p"}')
    assert type(detect_adapter(".")).__name__ == "PackageJsonAdapter"
    (project / ".ci.yml").write_text("node_version: '22'\n")
    assert type(detect_adapter(".")).__name__ == "YamlAdapter"


BROKEN_YAML = ["a: [", "a: 1\na: 2\n", "a:\n\tb: 1\n", "a: 1\n---\nb: 2\n"]


@pytest.mark.parametrize(
    "name, text",
    [(".ci.yml", text) for text in BROKEN_YAML]
    + [("pyproject.toml", t) for t in ("[tool]\nci = 5\n", "[tool]\nci = false\n", "tool = 5\n", "[tool\n",
                                      '[tool.ci]\na = "1"\na = "2"\n')]
    + [("package.json", "{"), ("package.json", '{"ci": "npm test"}')],
)
@pytest.mark.parametrize("command", [cli.compile, cli.scaffold])
def test_a_config_file_that_cannot_be_read_ends_in_one_line(project, capsys, name, text, command):
    (project / name).write_text(text)
    with pytest.raises(SystemExit) as e:
        command("recipe.yml", output="ci.yml", config_path=name)
    assert e.value.code == 1
    (line,) = [l for l in capsys.readouterr().err.splitlines() if l.startswith("error")]
    assert f"cannot read the config file {name}" in line
    assert (project / name).read_text() == text and not (project / "ci.yml").exists()


def test_a_list_in_a_ci_yml_that_was_found_is_not_overwritten(project):
    (project / ".ci.yml").write_text("- lint\n- test\n")
    assert detect_adapter(".") is None
    cli.scaffold("recipe.yml", output="ci.yml")  # into a pyproject.toml, as without one
    assert (project / ".ci.yml").read_text() == "- lint\n- test\n"
    assert "node_version" in (project / "pyproject.toml").read_text()


@pytest.mark.parametrize("text", BROKEN_YAML)
def test_a_broken_ci_yml_that_was_found_is_said_and_kept(project, capsys, text):
    (project / ".ci.yml").write_text(text)
    with pytest.raises(SystemExit):
        cli.scaffold("recipe.yml", output="ci.yml")
    assert "error: cannot read the config file .ci.yml" in capsys.readouterr().err
    assert (project / ".ci.yml").read_text() == text


@pytest.mark.parametrize("text", ["# our notes\n", "# our notes\n---\n", "# our notes"])
def test_the_comments_of_an_empty_ci_yml_stay(project, text):
    (project / ".ci.yml").write_text(text)
    cli.scaffold("recipe.yml", output="ci.yml")
    assert (project / ".ci.yml").read_text().startswith("# our notes\nnode_version: ")
    assert cli._load_config() == {"node_version": "<REQUIRED: node_version>"}


def test_a_folder_in_place_of_the_config_file_ends_in_one_line(project, capsys):
    (project / "ci.toml").mkdir()
    with pytest.raises(SystemExit):
        cli._load_config(config_path="ci.toml")
    assert "error: cannot read the config file ci.toml" in capsys.readouterr().err


@pytest.mark.parametrize("command", [cli.compile, cli.scaffold])
def test_a_ci_yml_that_was_found_and_cannot_be_opened_ends_in_one_line(project, capsys, command):
    (project / ".ci.yml").mkdir()
    with pytest.raises(SystemExit) as e:
        command("recipe.yml", output="ci.yml")
    assert e.value.code == 1
    assert "error: cannot read the config file .ci.yml" in capsys.readouterr().err


@pytest.mark.parametrize("ci", ["false", "0", '""', "[]", "null"])
def test_an_empty_ci_in_package_json_is_no_config(project, ci):
    (project / "package.json").write_text(f'{{"ci": {ci}}}')
    assert cli._load_config(config_adapter="package-json") == {}
    cli.scaffold("recipe.yml", output="ci.yml", config_adapter="package-json")
    written = json.loads((project / "package.json").read_text())
    assert written["ci"] == {"node_version": "<REQUIRED: node_version>"}


def test_package_json_is_utf_8_whatever_the_locale(project, monkeypatch):
    def open_cp1252(path, mode="r", encoding="cp1252"):  # what Windows does by default
        return open(path, mode, encoding=encoding)

    monkeypatch.setattr("reci.adapters.package_json.open", open_cp1252, raising=False)
    path = project / "package.json"
    path.write_text('{"author": "Zoë", "ci": {"title": "é"}}', encoding="utf-8")
    adapter = get_adapter("package-json")
    assert adapter.read(str(path)) == {"title": "é"}
    adapter.write(str(path), {"title": "è"})
    written = json.loads(path.read_text(encoding="utf-8"))
    assert written == {"author": "Zoë", "ci": {"title": "è"}}
