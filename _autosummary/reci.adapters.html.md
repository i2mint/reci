# reci.adapters

Config adapter registry.

### Functions

| [`adapter_for_file`](#reci.adapters.adapter_for_file)(path)       | The adapter that reads the config file `path`, by its name.   |
|-------------------------------------------------------------------------------|---------------------------------------------------------------|
| [`detect_adapter`](#reci.adapters.detect_adapter)(project_root) | Auto-detect the config adapter from project files.            |
| [`get_adapter`](#reci.adapters.get_adapter)(name)            | Get a config adapter by name.                                 |

### reci.adapters.adapter_for_file(path)

The adapter that reads the config file `path`, by its name.

```pycon
>>> type(adapter_for_file("web/package.json")).__name__
'PackageJsonAdapter'
>>> type(adapter_for_file("ci/settings.yaml")).__name__
'YamlAdapter'
>>> type(adapter_for_file("pyproject.toml")).__name__
'PyprojectTomlAdapter'
```

* **Return type:**
  [`ConfigAdapter`](reci.adapters.base.html.md#reci.adapters.base.ConfigAdapter)

### reci.adapters.detect_adapter(project_root)

Auto-detect the config adapter from project files.

A `package.json` without a `"ci"` mapping comes after `.ci.yml`; one that cannot be
read, or whose `"ci"` holds something that is no mapping, is not reci’s and is passed over; so is a
`.ci.yml` that holds a list or a text.

* **Return type:**
  [`ConfigAdapter`](reci.adapters.base.html.md#reci.adapters.base.ConfigAdapter) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### reci.adapters.get_adapter(name)

Get a config adapter by name.

* **Return type:**
  [`ConfigAdapter`](reci.adapters.base.html.md#reci.adapters.base.ConfigAdapter)

### Modules

| [`base`](reci.adapters.base.html.md#module-reci.adapters.base)                 | ConfigAdapter protocol — interface for reading/writing CI config.            |
|-------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`package_json`](reci.adapters.package_json.html.md#module-reci.adapters.package_json) | PackageJsonAdapter — reads `"ci"` key from package.json.                     |
| [`pyproject`](reci.adapters.pyproject.html.md#module-reci.adapters.pyproject)       | PyprojectTomlAdapter — reads `[tool.ci]` via tomlkit, round-trip preserving. |
| [`wads`](reci.adapters.wads.html.md#module-reci.adapters.wads)                 | WadsAdapter — reads `[tool.wads.ci]` for backward compatibility.             |
| [`yaml_adapter`](reci.adapters.yaml_adapter.html.md#module-reci.adapters.yaml_adapter) | YamlAdapter — reads `.ci.yml` via ruamel.yaml.                               |
