# Changelog

## Unreleased

- Per-field comparator hooks: pass a `DriftlyComparator` (Python) or `defineComparator(...)` (TypeScript) for `trail`, `usage` or `graph`. Comparator ids are versioned as `name@version`. The default is `driftly.exact@1`.
- Each diff names its comparator and can carry diagnostics from an optional `diagnose` function. `redact` keeps raw values out of the diff.
- Results record the comparator id used for each field. Fixtures can pin comparator versions, and a run fails with `ComparatorMismatch` / `ComparatorMismatchError` before the runner executes if a pin does not match.
- `runSuite` and `passed` move into the TypeScript core; `driftly/runner-local` re-exports them.
- Both languages compare numbers as JavaScript doubles do, and an omitted golden or observed field compares equal to `null`, so a fixture gets the same verdict in Python and TypeScript.
- Python package version 0.1.0.
- Consolidated TypeScript and Python implementations into one primitive repository.
