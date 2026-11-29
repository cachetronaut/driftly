from __future__ import annotations

import inspect
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

FIELDS = ("trail", "usage", "graph")
_SAFE_INTEGER = 2**53
_COMPARATOR_ID = re.compile(r"^[A-Za-z0-9_.:/-]+@[A-Za-z0-9_.-]+$")


class ComparatorMismatch(ValueError):
    pass


@dataclass(frozen=True)
class DriftlyComparator:
    id: str
    matches: Callable[[Any, Any], bool]
    diagnose: Callable[[Any, Any], Any] | None = None
    redact: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not _COMPARATOR_ID.match(self.id):
            raise ValueError(f"Comparator id must look like name@version, got {self.id!r}")
        if not callable(self.matches):
            raise TypeError(f"Comparator {self.id} needs a callable matches")
        if self.diagnose is not None and not callable(self.diagnose):
            raise TypeError(f"Comparator {self.id} diagnose must be callable")


def _exact(expected: Any, actual: Any) -> bool:
    return canonicalize(expected) == canonicalize(actual)


EXACT = DriftlyComparator(id="driftly.exact@1", matches=_exact)


@dataclass(frozen=True)
class DriftlyGolden:
    trail: Any
    usage: Any
    graph: Any | None = None


@dataclass(frozen=True)
class DriftlyFixture:
    id: str
    golden: DriftlyGolden
    input: Any | None = None
    setup: Any | None = None
    comparators: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DriftlyObserved:
    trail: Any
    usage: Any
    graph: Any | None = None


@dataclass(frozen=True)
class DriftlyDiff:
    field: str
    expected: Any
    actual: Any
    comparator: str = EXACT.id
    diagnostics: Any | None = None


@dataclass(frozen=True)
class DriftlyResult:
    id: str
    ok: bool
    diffs: list[DriftlyDiff] = field(default_factory=list)
    comparators: dict[str, str] = field(default_factory=dict, compare=False)


Comparators = Mapping[str, DriftlyComparator]


class DriftlyRunner(Protocol):
    def run(self, fixture: DriftlyFixture) -> DriftlyObserved: ...


async def run_driftly(
    fixture: DriftlyFixture, runner: DriftlyRunner, comparators: Comparators | None = None
) -> DriftlyResult:
    pins = dict(fixture.comparators)
    chosen = resolve_comparators(comparators, pins)
    observed = runner.run(fixture)
    if inspect.isawaitable(observed):
        observed = await observed
    return compare_driftly(
        fixture.id,
        fixture.golden,
        cast(DriftlyObserved, observed),
        chosen,
        pinned=pins,
    )


def compare_driftly(
    id: str,
    golden: DriftlyGolden,
    observed: DriftlyObserved,
    comparators: Comparators | None = None,
    *,
    pinned: Mapping[str, str] | None = None,
) -> DriftlyResult:
    chosen = resolve_comparators(comparators, pinned)
    diffs: list[DriftlyDiff] = []
    for name in FIELDS:
        diff = _compare_field(name, getattr(golden, name), getattr(observed, name), chosen[name])
        if diff is not None:
            diffs.append(diff)
    return DriftlyResult(
        id=id,
        ok=not diffs,
        diffs=diffs,
        comparators={name: chosen[name].id for name in FIELDS},
    )


def resolve_comparators(
    comparators: Comparators | None = None, pinned: Mapping[str, str] | None = None
) -> dict[str, DriftlyComparator]:
    supplied = dict(comparators or {})
    pins = dict(pinned or {})
    for name, value in supplied.items():
        if name not in FIELDS:
            raise ValueError(f"Unknown Driftly field {name!r}; expected one of {FIELDS}")
        if not isinstance(value, DriftlyComparator):
            raise TypeError(f"Comparator for {name!r} must be a DriftlyComparator")
    for name in pins:
        if name not in FIELDS:
            raise ValueError(f"Unknown Driftly field {name!r}; expected one of {FIELDS}")
    chosen = {name: supplied.get(name, EXACT) for name in FIELDS}
    for name, wanted in pins.items():
        if chosen[name].id != wanted:
            raise ComparatorMismatch(
                f"Fixture pins {name} to {wanted}, but the comparator is {chosen[name].id}"
            )
    return chosen


async def run_suite(
    fixtures: list[DriftlyFixture],
    runner: DriftlyRunner,
    comparators: Comparators | None = None,
) -> list[DriftlyResult]:
    results: list[DriftlyResult] = []
    for fixture in fixtures:
        results.append(await run_driftly(fixture, runner, comparators))
    return results


def passed(results: list[DriftlyResult]) -> bool:
    return all(result.ok for result in results)


def vouchr_to_fixture(
    record: Any, input: Any | None = None, setup: Any | None = None
) -> DriftlyFixture:
    return DriftlyFixture(
        id=record["runId"] if isinstance(record, dict) else record.run_id,
        input=input,
        setup=setup,
        golden=DriftlyGolden(
            trail=record["decisions"] if isinstance(record, dict) else record.decisions,
            usage=record["usage"] if isinstance(record, dict) else record.usage,
            graph=record.get("events") if isinstance(record, dict) else record.events,
        ),
    )


def canonicalize(value: object) -> str:
    return json.dumps(
        _integral(value), sort_keys=True, separators=(",", ":"), default=_json_default
    )


def _integral(value: object) -> object:
    if value is None or isinstance(value, bool | str):
        return value
    if isinstance(value, int | float):
        double = float(value)
        if double.is_integer() and abs(double) <= _SAFE_INTEGER:
            return int(double)
        return double
    if isinstance(value, dict):
        return {key: _integral(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_integral(item) for item in value]
    if hasattr(value, "__dict__") and not isinstance(value, type):
        return _integral(_json_default(value))
    return value


def _compare_field(
    name: str, expected: Any, actual: Any, comparator: DriftlyComparator
) -> DriftlyDiff | None:
    verdict = comparator.matches(expected, actual)
    if not isinstance(verdict, bool):
        raise TypeError(f"Comparator {comparator.id} returned {verdict!r} instead of a bool")
    if verdict:
        return None
    diagnostics = None if comparator.diagnose is None else comparator.diagnose(expected, actual)
    return DriftlyDiff(
        field=name,
        expected=None if comparator.redact else expected,
        actual=None if comparator.redact else actual,
        comparator=comparator.id,
        diagnostics=diagnostics,
    )


def _json_default(value: object) -> object:
    if hasattr(value, "__dict__"):
        return {key: item for key, item in vars(value).items() if item is not None}
    raise TypeError(f"Cannot serialize {type(value)!r}")
