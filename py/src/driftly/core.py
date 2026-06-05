from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from typing import Any, Protocol, cast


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


@dataclass(frozen=True)
class DriftlyResult:
    id: str
    ok: bool
    diffs: list[DriftlyDiff] = field(default_factory=list)


class DriftlyRunner(Protocol):
    def run(self, fixture: DriftlyFixture) -> DriftlyObserved: ...


async def run_driftly(fixture: DriftlyFixture, runner: DriftlyRunner) -> DriftlyResult:
    observed = runner.run(fixture)
    if inspect.isawaitable(observed):
        observed = await observed
    return compare_driftly(fixture.id, fixture.golden, cast(DriftlyObserved, observed))


def compare_driftly(id: str, golden: DriftlyGolden, observed: DriftlyObserved) -> DriftlyResult:
    diffs: list[DriftlyDiff] = []
    _compare_field(diffs, "trail", golden.trail, observed.trail)
    _compare_field(diffs, "usage", golden.usage, observed.usage)
    _compare_field(diffs, "graph", golden.graph, observed.graph)
    return DriftlyResult(id=id, ok=not diffs, diffs=diffs)


async def run_suite(fixtures: list[DriftlyFixture], runner: DriftlyRunner) -> list[DriftlyResult]:
    results: list[DriftlyResult] = []
    for fixture in fixtures:
        results.append(await run_driftly(fixture, runner))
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
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=_json_default)


def _compare_field(diffs: list[DriftlyDiff], field: str, expected: Any, actual: Any) -> None:
    if canonicalize(expected) != canonicalize(actual):
        diffs.append(DriftlyDiff(field=field, expected=expected, actual=actual))


def _json_default(value: object) -> object:
    if hasattr(value, "__dict__"):
        return {key: item for key, item in vars(value).items() if item is not None}
    raise TypeError(f"Cannot serialize {type(value)!r}")
