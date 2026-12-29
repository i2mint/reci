# reci.adapters.package_json

PackageJsonAdapter — reads `"ci"` key from package.json.

### Classes

| [`PackageJsonAdapter`](#reci.adapters.package_json.PackageJsonAdapter)()   | Read/write CI config from `"ci"` key in package.json.   |
|-------------------------------------------------------------------------|---------------------------------------------------------|

### *class* reci.adapters.package_json.PackageJsonAdapter

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Read/write CI config from `"ci"` key in package.json.

#### read_ci(path)

The `"ci"` mapping, None when there is none or it is empty in another way
(`false`, `""`); `ValueError` for anything else.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)
