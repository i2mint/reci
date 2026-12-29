"""Which config file is read, and that the command says so."""

import json

import pytest

from reci import __main__ as cli
from reci.adapters import adapter_for_file, get_adapter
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
