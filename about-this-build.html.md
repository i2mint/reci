# About this build

This documentation was built on **2026-12-23 16:35 UTC** from commit 179be2e on branch main, for **reci 0.0.39** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 179be2edef7edcb73876ff4264d594a46c05479a |
| Branch              | main                                     |
| Tags at this commit | 0.0.39                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/reci           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/reci                                                                   |
| Run          | 51383049166                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 4a00df8b9a8d079f29a57318a61dfe519febe66e (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.28  |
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

Latest release: 0.0.39, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/reci && cd reci
git checkout 179be2edef7edcb73876ff4264d594a46c05479a
pip install "epythet==0.2.28"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
