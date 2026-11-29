# driftly

Python implementation of Driftly.

For product-level context, shared contracts, and cross-language repository information, see the public repository: https://github.com/cachetronaut/driftly.

## Install

```sh
pip install driftly
```

## Import

```python
import driftly
```

## Comparators

Each golden field (`trail`, `usage`, `graph`) is compared with a comparator. The default is `EXACT` (`driftly.exact@1`), which compares canonical JSON. Pass your own per field. Comparator ids are versioned as `name@version`, and each result records the ids it used:

```python
from driftly import DriftlyComparator, run_driftly

selection = DriftlyComparator(
    id="selection-set@1",
    matches=lambda expected, actual: set(expected) == set(actual),
    diagnose=lambda expected, actual: {"missing": sorted(set(expected) - set(actual))},
)

result = await run_driftly(fixture, runner, {"trail": selection})
result.comparators  # {"trail": "selection-set@1", "usage": "driftly.exact@1", ...}
```

`diagnose` runs only on a mismatch, and its value is stored on the diff. Set `redact=True` to keep raw expected and actual values out of the diff and keep only the diagnostics.

A fixture can pin comparator versions with `comparators={"trail": "selection-set@1"}`. If the comparator supplied for that field has a different id, the run raises `ComparatorMismatch` before the runner executes.

## Development

Run from `py/`:

```sh
uv sync --dev
uv run --with ruff ruff check .
uv run --with ruff ruff format --check .
uv run --with ty ty check
uv run --with pytest --with pytest-asyncio python -m pytest
```

## License

MIT
