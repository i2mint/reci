# About this build

This documentation was built on **2026-12-29 20:37 UTC** from commit 9f0a89b on branch main, for **reci 0.0.42** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 9f0a89b7d3ccd354b0795bc51985542b96c8e81a |
| Branch              | main                                     |
| Tags at this commit | 0.0.42                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/reci           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/reci                                                                   |
| Run          | 52608515377                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 3bc3aac2bc85e25bf0a2183a3d48122b195940e3 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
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

Latest release: 0.0.42, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/reci && cd reci
git checkout 9f0a89b7d3ccd354b0795bc51985542b96c8e81a
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
