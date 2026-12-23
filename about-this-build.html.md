# About this build

This documentation was built on **2026-12-23 17:14 UTC** from commit 9e44f86 on branch main, for **reci 0.0.40** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 9e44f86617b0f239162a0663664ce4ddef38324a |
| Branch              | main                                     |
| Tags at this commit | 0.0.40                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/reci           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/reci                                                                   |
| Run          | 51391276876                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 77a63456293d6b5f2d3b9526b52e40827e7d5772 (in the history of the built commit) |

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

Latest release: 0.0.40, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/reci && cd reci
git checkout 9e44f86617b0f239162a0663664ce4ddef38324a
pip install "epythet==0.2.31"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
