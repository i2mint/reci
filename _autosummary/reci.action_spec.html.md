# reci.action_spec

Action contract model — parsed from `action.yml` metadata.

An [`ActionSpec`](#reci.action_spec.ActionSpec) captures the typed input/output contract of a GitHub
Action so that downstream modules (graph, compiler, validation) can reason
about data flow without fetching YAML at every step.

Where the metadata comes from depends on the `uses:` value ([`action_kind()`](#reci.action_spec.action_kind)):

- `./path`, an action kept in the same repository, is read from disk;
- `owner/repo/path@ref` is fetched from GitHub, anonymously first, then with the token
  in `GH_TOKEN` or `GITHUB_TOKEN` if there is one (an action in a private repository).
  What was fetched is kept ([`action_cache_dir()`](#reci.action_spec.action_cache_dir)): a full commit SHA never changes and
  is not fetched again, a branch or tag is read from there only when GitHub is not reached;
- `docker://image` has no metadata, so no contract.

### Functions

| [`action_cache_dir`](#reci.action_spec.action_cache_dir)()                           | The folder that keeps fetched action files: `reci/actions` in the user's cache.                                                                                                      |
|-----------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`action_kind`](#reci.action_spec.action_kind)(ref)                             | Where a `uses:` value points: `"local"`, `"docker"` or `"github"`.                                                                                                                   |
| [`action_local_name`](#reci.action_spec.action_local_name)(ref)                       | Extract the last path segment of an action ref, normalized; for a local action or an image, with what a step id cannot hold replaced (GitHub takes letters, digits, `_` and `-`).    |
| [`action_spec_from_declaration`](#reci.action_spec.action_spec_from_declaration)(ref, \*[, ...]) | Build an [`ActionSpec`](#reci.action_spec.ActionSpec) from inline recipe declarations.                                                                                |
| [`action_spec_from_ref`](#reci.action_spec.action_spec_from_ref)(ref, \*[, root])        | The [`ActionSpec`](#reci.action_spec.ActionSpec) of a `uses:` value: fetched from GitHub, or read from the repository at `root` when it is a local action (`./path`). |
| [`fetch_action_yml`](#reci.action_spec.fetch_action_yml)(ref)                        | Fetch and parse an `action.yml` (or `action.yaml`) from GitHub.                                                                                                                      |
| [`normalize_name`](#reci.action_spec.normalize_name)(name)                         | Canonical form: lowercase, hyphens/spaces → underscores.                                                                                                                             |
| [`parse_action_spec`](#reci.action_spec.parse_action_spec)(ref, \*, action_yml_data)  | Build an [`ActionSpec`](#reci.action_spec.ActionSpec) from a ref string and parsed action.yml data.                                                                   |
| [`read_local_action_yml`](#reci.action_spec.read_local_action_yml)(ref, \*[, root])       | Read the metadata of `./path`, an action kept in the repository at `root`.                                                                                                           |

### Classes

| [`ActionSpec`](#reci.action_spec.ActionSpec)(ref[, inputs, outputs, composite])   | The typed contract of a single GitHub Action.                                                            |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| [`InputSpec`](#reci.action_spec.InputSpec)(name[, required, default, ...])       | One declared input of a GitHub Action.                                                                   |
| [`OutputSpec`](#reci.action_spec.OutputSpec)(name[, description, original_name])  | One declared output of a GitHub Action (see [`InputSpec`](#reci.action_spec.InputSpec)). |

### Exceptions

| [`ActionFetchError`](#reci.action_spec.ActionFetchError)   | Raised when an action.yml cannot be retrieved.   |
|---------------------------------------------------------------------|--------------------------------------------------|

### *exception* reci.action_spec.ActionFetchError

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Raised when an action.yml cannot be retrieved.

### *class* reci.action_spec.ActionSpec(ref, inputs=dict(), outputs=dict(), composite=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The typed contract of a single GitHub Action.

*inputs* and *outputs* are keyed by **normalized** name.

#### composite *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

`runs.using: composite`.  Only a composite action must declare every
output it sets; a JavaScript or Docker action may set undeclared ones.

### *class* reci.action_spec.InputSpec(name, required=False, default=None, description='', original_name='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One declared input of a GitHub Action.

*name* is normalized (used for matching); *original_name* is the spelling
in `action.yml` (used when emitting, since GitHub does not map `_` to
`-`).

#### *property* emitted_name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The spelling to write into a workflow.

### *class* reci.action_spec.OutputSpec(name, description='', original_name='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One declared output of a GitHub Action (see [`InputSpec`](#reci.action_spec.InputSpec)).

#### *property* emitted_name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The spelling to write into a workflow.

### reci.action_spec.action_cache_dir()

The folder that keeps fetched action files: `reci/actions` in the user’s cache.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### reci.action_spec.action_kind(ref)

Where a `uses:` value points: `"local"`, `"docker"` or `"github"`.

```pycon
>>> action_kind("./.github/actions/build"), action_kind("docker://alpine:3.20")
('local', 'docker')
>>> action_kind("actions/checkout@v4")
'github'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### reci.action_spec.action_local_name(ref)

Extract the last path segment of an action ref, normalized; for a local action or an
image, with what a step id cannot hold replaced (GitHub takes letters, digits, `_`
and `-`).

```pycon
>>> action_local_name('i2mint/wads/actions/run-tests@master')
'run_tests'
>>> action_local_name('actions/checkout@v4')
'checkout'
>>> action_local_name('./tools/run-it/'), action_local_name('docker://alpine:3.20')
('run_it', 'alpine_3_20')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### reci.action_spec.action_spec_from_declaration(ref, `*`, inputs=None, outputs=None)

Build an [`ActionSpec`](#reci.action_spec.ActionSpec) from inline recipe declarations.

Used when the recipe manually annotates inputs/outputs for a `run:`
step or overrides the fetched metadata.

* **Return type:**
  [`ActionSpec`](#reci.action_spec.ActionSpec)

### reci.action_spec.action_spec_from_ref(ref, `*`, root='.')

The [`ActionSpec`](#reci.action_spec.ActionSpec) of a `uses:` value: fetched from GitHub, or read from the
repository at `root` when it is a local action (`./path`).

* **Return type:**
  [`ActionSpec`](#reci.action_spec.ActionSpec)

### reci.action_spec.fetch_action_yml(ref)

Fetch and parse an `action.yml` (or `action.yaml`) from GitHub.

A ref that names a full commit SHA is read from the cache when it is there; any other
only when GitHub cannot be reached, with a warning in the log.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### reci.action_spec.normalize_name(name)

Canonical form: lowercase, hyphens/spaces → underscores.

```pycon
>>> normalize_name('python-version')
'python_version'
>>> normalize_name('Root Dir')
'root_dir'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### reci.action_spec.parse_action_spec(ref, `*`, action_yml_data)

Build an [`ActionSpec`](#reci.action_spec.ActionSpec) from a ref string and parsed action.yml data.

* **Return type:**
  [`ActionSpec`](#reci.action_spec.ActionSpec)

### reci.action_spec.read_local_action_yml(ref, `*`, root='.')

Read the metadata of `./path`, an action kept in the repository at `root`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
