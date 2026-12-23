# About this build

This documentation was built on **2026-12-23 17:17 UTC** from commit 5074abb on branch main, for **reci 0.0.41** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.41) is ahead of the latest release on PyPI (0.0.40): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 5074abb6df0812cbed5f963c02227eb4349dd948 |
| Branch              | main                                     |
| Tags at this commit | 0.0.41                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/reci           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/reci                                                                   |
| Run          | 51391879283                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 1cc648f8272e08eee771b447f11b8aba5a3e0df8 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.31  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme sphinxawesome_theme) |
| accent        | #753c86                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.40, older than the documented version (0.0.41).

## Reproduce

```bash
git clone https://github.com/i2mint/reci && cd reci
git checkout 5074abb6df0812cbed5f963c02227eb4349dd948
pip install "epythet==0.2.31"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
