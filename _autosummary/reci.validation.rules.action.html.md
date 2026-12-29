# reci.validation.rules.action

Action metadata validation rules (ACT002, ACT004).

### Functions

| [`check_action_not_found`](#reci.validation.rules.action.check_action_not_found)(graph, config)   | Referenced action has no ActionSpec (could not be fetched or parsed).   |
|------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`check_bind_on_image`](#reci.validation.rules.action.check_bind_on_image)(graph, config)      | `bind:` on a `docker://` step, which declares no inputs to bind.        |

### reci.validation.rules.action.check_action_not_found(graph, config)

Referenced action has no ActionSpec (could not be fetched or parsed).

A `docker://` step never has one: an image declares no inputs or outputs.

* **Return type:**
  [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`Finding`](reci.validation.report.html.md#reci.validation.report.Finding)]

### reci.validation.rules.action.check_bind_on_image(graph, config)

`bind:` on a `docker://` step, which declares no inputs to bind.

* **Return type:**
  [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`Finding`](reci.validation.report.html.md#reci.validation.report.Finding)]
