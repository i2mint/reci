# reci.adapters.yaml_adapter

YamlAdapter — reads `.ci.yml` via ruamel.yaml.

### Classes

| [`YamlAdapter`](#reci.adapters.yaml_adapter.YamlAdapter)()   | Read/write CI config from a `.ci.yml` file.   |
|------------------------------------------------------------------|-----------------------------------------------|

### *class* reci.adapters.yaml_adapter.YamlAdapter

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Read/write CI config from a `.ci.yml` file.

#### holds_config(path)

Whether `path` can be reci’s: False for a list or a text. A file that
cannot be read can, and `read()` says what is wrong with it.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
