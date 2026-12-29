# reci

Compile declarative CI recipes into fully-wired GitHub Actions workflows with typed data-flow validation.

To install:	`pip install reci`

## Why reci

Writing GitHub Actions workflows by hand means wading through hundreds of lines of
boilerplate: forwarding step outputs to job outputs, threading `needs.X.outputs.Y`
expressions across jobs, and copy-pasting config values that belong in one place.
When something changes you touch a dozen lines across three jobs — and one typo
silently breaks your pipeline.

**reci** lets you write a short recipe that says *what* your CI does (which actions,
in what order, with what config), and the compiler handles *how* — auto-wiring
cross-job outputs, injecting config from `pyproject.toml`, and validating data-flow
before you push.

## Agent skills (recommended)

reci ships with CLI and Python APIs (see [below]()), but the best way to use it
is through **AI agent skills** — structured instructions that let coding assistants
operate reci on your behalf. Instead of memorizing CLI flags and YAML syntax, just
say what you want:

-  *“Set up CI for this project”*
-  *“Migrate my existing workflow to reci”*
-  *“What CI actions make sense here?”*

### Available skills

| Skill                                      | What it does                                                                       |
|--------------------------------------------|------------------------------------------------------------------------------------|
| [ci-setup](reci/data/skills/ci-setup/)     | Examines your project, proposes a CI plan, writes a recipe, compiles to a workflow |
| [ci-migrate](reci/data/skills/ci-migrate/) | Converts an existing GitHub Actions workflow into a reci recipe                    |
| [ci-advisor](reci/data/skills/ci-advisor/) | Interactive discussion about what CI pipeline makes sense for your project         |
| [reci-dev](reci/data/skills/reci-dev/)     | Guide for contributors — architecture, adding rules, adding adapters               |

### Using the skills

The skills live in `reci/data/skills/`, so they ship inside `pip install reci` and any agent host can install them from the repo with the GitHub CLI (`gh` 2.90+):

```bash
gh skill install i2mint/reci ci-setup
gh skill install i2mint/reci ci-migrate
gh skill install i2mint/reci ci-advisor
```

**Claude Code** — symlink or copy the skills into your project or your personal skills directory (from a checkout, or from the installed package’s `reci/data/skills/`):

```bash
# Make available to all your projects
ln -s /path/to/reci/reci/data/skills/ci-setup ~/.claude/skills/ci-setup
ln -s /path/to/reci/reci/data/skills/ci-migrate ~/.claude/skills/ci-migrate
ln -s /path/to/reci/reci/data/skills/ci-advisor ~/.claude/skills/ci-advisor

# Or just for one project
ln -s /path/to/reci/reci/data/skills/ci-setup my-project/.claude/skills/ci-setup
```

Then invoke with `/ci-setup`, `/ci-migrate`, or `/ci-advisor` in Claude Code.
See the [Claude Code skills docs](https://docs.anthropic.com/en/docs/claude-code/skills) for details.

**Other agents** — the skills are plain Markdown files following the open
[Agent Skills standard](https://agentskills.org). For Cursor, Copilot, Windsurf,
and other tools, see the standard’s
[integration guide](https://agentskills.org/integrations).

## Quick start

```python
from reci import (
    parse_recipe_string,
    compile_recipe,
    dump_workflow,
    ActionSpec,
    InputSpec,
    OutputSpec,
)

recipe = parse_recipe_string("""
name: CI
on: [push, pull_request]

jobs:
  test:
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '${{ config.python_version }}'
      - id: run_tests
        run: pytest
""")

# Action specs can be fetched from GitHub or provided manually
specs = {
    "actions/checkout@v4": ActionSpec(ref="actions/checkout@v4"),
    "actions/setup-python@v5": ActionSpec(
        ref="actions/setup-python@v5",
        inputs={"python_version": InputSpec(name="python_version", default="3.x")},
    ),
}

config = {"python_version": "3.12"}
workflow = compile_recipe(recipe, specs, config=config)
print(dump_workflow(workflow))
```

The compiler:

- Injects a `setup` job that exports config values as job outputs
- Rewrites `${{ config.* }}` to `${{ needs.setup.outputs.* }}`
- Auto-wires `needs:` edges from data-flow dependencies
- Generates the cross-job output forwarding ceremony (step output -> job output -> `needs` consumption)

## CLI

```bash
# Inspect an action's input/output contract
reci inspect actions/setup-python@v5

# Compile a recipe to workflow YAML
reci compile recipe.yml --output .github/workflows/ci.yml

# Validate a recipe + config
reci validate --recipe recipe.yml --format cli

# Scaffold a config skeleton from a recipe
reci scaffold recipe.yml
```

## Five-level input resolution

For each action input, the compiler resolves its value using this precedence:

1. **Explicit `with:`** in the recipe — used verbatim
2. **Upstream output match** — `${{ steps.<id>.outputs.<name> }}`; an output of another job (`${{ needs.<job>.outputs.<name> }}`) feeds only a required input or one that `bind:` names (`bind: {ref: ref}` to opt in), so across jobs an optional input that merely shares a name with an output (`ref` of `actions/checkout`) keeps its default
3. **Config value** (scoped `action__key`, then shared `key`) — `${{ needs.setup.outputs.<key> }}`
4. **Default from action.yml** — omitted (GitHub uses the default)
5. **Required + no source** — validation error

## Validation

ESLint-style severity (`error`/`warning`/`info`) with ruff-style rule prefixes:

| Rule    | Category   | What it catches                                                                                                                                                                 |
|---------|------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| DAG001  | Structure  | Cycle detected                                                                                                                                                                  |
| DAG002  | Structure  | Duplicate output name in a job (a warning: a reader in the same job is reported by FLOW002 and gets the nearest producer; a reader in another job gets the job’s last producer) |
| DAG004  | Structure  | A step neither consumes nor produces any wired data (isolated node)                                                                                                             |
| DAG005  | Structure  | Data flow between jobs makes their `needs` form a cycle                                                                                                                         |
| DAG006  | Structure  | `needs:` names a job that does not exist (`setup` exists only with config)                                                                                                      |
| DAG007  | Structure  | A recipe job is named `setup` while config is supplied                                                                                                                          |
| FLOW001 | Data flow  | Required input has no source                                                                                                                                                    |
| FLOW002 | Data flow  | Ambiguous wiring (multiple upstream matches, in a job or across jobs)                                                                                                           |
| FLOW004 | Data flow  | Declared output never consumed downstream (info)                                                                                                                                |
| FLOW005 | Data flow  | A string output wired to a likely-boolean input                                                                                                                                 |
| FLOW006 | Data flow  | Job output consumed downstream comes from a matrix job (non-deterministic) or a job with `if:` (skipped consumer)                                                               |
| FLOW007 | Data flow  | `steps.<id>.outputs.<n>` or `needs.<job>.outputs.<n>` reference that resolves to nothing (unknown or not-yet-run step, undeclared output, job not needed)                       |
| CONF001 | Config     | Required config key missing                                                                                                                                                     |
| CONF003 | Config     | Config key present but neither referenced by any action input nor written as `${{ config.key }}` in the recipe (info)                                                           |
| CONF004 | Config     | `${{ config.X }}` names a key that is not in the config, or sits where GitHub has no `needs` context (workflow `env`, job `permissions`)                                        |
| CONF005 | Config     | A config key is not a valid output id, or a value holds characters (CR, NUL, C0/C1 controls, U+2028/9) the setup job cannot export unchanged                                    |
| CONF006 | Config     | An empty-string config value overrides the default of an action input                                                                                                           |
| CONF007 | Config     | A `<REQUIRED: ...>` placeholder written by `reci scaffold` was left unfilled                                                                                                    |
| CONF008 | Config     | An `if:` that is just a boolean config value (`if: config.flag`): config values reach the workflow as strings, so it is true for `'false'` too; compare with `== 'true'`        |
| PURE001 | Purity     | `run:` step breaks typed contract                                                                                                                                               |
| PURE002 | Purity     | A `run:` step writes to `$GITHUB_OUTPUT` (info)                                                                                                                                 |
| ACT002  | Action     | Referenced action not found (never for a `docker://` image, which has no contract)                                                                                              |
| ACT004  | Action     | `bind:` on a `docker://` step: an image declares no inputs to bind                                                                                                              |

Planned, not implemented yet (each lands with accept and reject tests when a real workflow needs it): FLOW003 (input resolved from an action.yml default), CONF002 (optional config key missing), PURE003 (`if:` on a step, with pattern alternatives), ACT001 (`required: true` in action.yml not enforced at runtime), ACT003 (action output not declared in action.yml). The design notes behind them are in `misc/docs/ci_tool_research_report.md`.

## Config adapters

Read CI config from your project file of choice:

| Adapter        | Section          | Library              |
|----------------|------------------|----------------------|
| `pyproject`    | `[tool.ci]`      | tomlkit (round-trip) |
| `wads`         | `[tool.wads.ci]` | tomlkit              |
| `package-json` | `"ci"` key       | json                 |
| `yaml`         | `.ci.yml`        | ruamel.yaml          |

Without `--config-adapter`, the file decides: the one `--config-path` names, else the first of `pyproject.toml`, a `package.json` with a `"ci"` mapping, `.ci.yml` and any other `package.json` (unless what they hold for reci is no mapping) in the current folder. The command says on stderr which file it read, or that there is none. `[tool.wads.ci]` is read only with `--config-adapter wads`.

## Where actions are read from

| `uses:`               | Contract read from                                                                                                             |
|-----------------------|--------------------------------------------------------------------------------------------------------------------------------|
| `owner/repo/path@ref` | GitHub. A private repository needs a token in `GH_TOKEN` or `GITHUB_TOKEN`, sent only when the file cannot be read without one |
| `./path`              | `action.yml` on disk, in the repository that holds the workflow (`validate`: the recipe)                                       |
| `docker://image`      | none: an image declares no inputs or outputs                                                                                   |

Fetched files are kept in `~/.cache/reci/actions` (`$XDG_CACHE_HOME`, or `%LOCALAPPDATA%` on Windows). An action pinned to a full commit SHA is fetched once. A tag or a branch is fetched at each run, and its last copy serves, with a warning, when GitHub cannot be reached.

## The recipe format

A recipe looks like a GitHub Actions workflow with reci extensions:

- **`${{ config.* }}`** — references to config values (resolved from pyproject.toml etc.)
- **`bind:`** — input renaming (`bind: {tag_name: version}` wires upstream output `version` to input `tag_name`)
- **`outputs:`** on `run:` steps — manual output annotation for untyped steps

```yaml
name: Python CI
on: [push, pull_request]

jobs:
  test:
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '${{ config.python_version }}'
      - run: pytest

  publish:
    needs: [test]
    steps:
      - uses: actions/checkout@v4
      - id: bump
        uses: i2mint/isee/actions/bump-version-number@master
      - uses: i2mint/wads/actions/git-tag@master
        bind:
          tag_name: version  # wire bump's "version" output to git-tag's "tag_name" input
```
