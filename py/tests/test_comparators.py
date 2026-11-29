from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

import pytest

from driftly import (
    EXACT,
    ComparatorMismatch,
    DriftlyComparator,
    DriftlyFixture,
    DriftlyGolden,
    DriftlyObserved,
    DriftlyResult,
    compare_driftly,
    run_driftly,
    run_suite,
)


def _words(value: Any) -> list[str]:
    return [word for word in str(value).lower().split() if word not in {"um", "uh"}]


SPOKEN = DriftlyComparator(
    id="spoken-words@1",
    matches=lambda expected, actual: _words(expected) == _words(actual),
    diagnose=lambda expected, actual: {
        "expected_words": len(_words(expected)),
        "actual_words": len(_words(actual)),
        "missing": len(set(_words(expected)) - set(_words(actual))),
    },
    redact=True,
)

SELECTION = DriftlyComparator(
    id="selection-set@2",
    matches=lambda expected, actual: set(expected) == set(actual),
    diagnose=lambda expected, actual: {
        "missing": sorted(set(expected) - set(actual)),
        "extra": sorted(set(actual) - set(expected)),
    },
)


def test_default_comparator_is_exact_and_recorded_per_field() -> None:
    result = compare_driftly(
        "case", DriftlyGolden(trail=[1], usage={}), DriftlyObserved(trail=[1], usage={})
    )

    assert result.ok
    assert result.comparators == {"trail": EXACT.id, "usage": EXACT.id, "graph": EXACT.id}


def test_custom_comparator_tolerates_differences_it_was_built_for() -> None:
    result = compare_driftly(
        "case",
        DriftlyGolden(trail="turn the lights on", usage=["a", "b"]),
        DriftlyObserved(trail="um turn the uh lights on", usage=["b", "a"]),
        {"trail": SPOKEN, "usage": SELECTION},
    )

    assert result.ok
    assert result.comparators["trail"] == "spoken-words@1"
    assert result.comparators["usage"] == "selection-set@2"


def test_diagnostics_describe_the_mismatch_and_redaction_drops_raw_values() -> None:
    result = compare_driftly(
        "case",
        DriftlyGolden(trail="turn the lights on", usage=["a", "b"]),
        DriftlyObserved(trail="turn the lights off", usage=["a", "c"]),
        {"trail": SPOKEN, "usage": SELECTION},
    )

    assert not result.ok
    trail, usage = result.diffs
    assert trail.field == "trail"
    assert trail.comparator == "spoken-words@1"
    assert trail.expected is None and trail.actual is None
    assert trail.diagnostics == {"expected_words": 4, "actual_words": 4, "missing": 1}
    assert usage.expected == ["a", "b"] and usage.actual == ["a", "c"]
    assert usage.diagnostics == {"missing": ["b"], "extra": ["c"]}


def test_exact_diff_carries_no_diagnostics() -> None:
    result = compare_driftly(
        "case", DriftlyGolden(trail=[1], usage={}), DriftlyObserved(trail=[2], usage={})
    )

    assert result.diffs[0].comparator == EXACT.id
    assert result.diffs[0].diagnostics is None


def test_fixture_pin_must_match_the_supplied_comparator_version() -> None:
    fixture = DriftlyFixture(
        id="pinned",
        golden=DriftlyGolden(trail=["a"], usage={}),
        comparators={"trail": "selection-set@1"},
    )

    with pytest.raises(ComparatorMismatch):
        asyncio.run(run_driftly(fixture, StaticRunner(fixture.golden), {"trail": SELECTION}))
    with pytest.raises(ComparatorMismatch):
        asyncio.run(run_driftly(fixture, StaticRunner(fixture.golden)))

    pinned_to_current = DriftlyFixture(
        id="pinned",
        golden=DriftlyGolden(trail=["a"], usage={}),
        comparators={"trail": "selection-set@2", "usage": EXACT.id},
    )
    results = asyncio.run(
        run_suite([pinned_to_current], StaticRunner(pinned_to_current.golden), {"trail": SELECTION})
    )
    assert results[0].ok


def test_pin_is_checked_before_the_runner_executes() -> None:
    calls: list[str] = []

    class CountingRunner:
        def run(self, fixture: DriftlyFixture) -> DriftlyObserved:
            calls.append(fixture.id)
            return DriftlyObserved(trail=fixture.golden.trail, usage=fixture.golden.usage)

    fixture = DriftlyFixture(
        id="pinned", golden=DriftlyGolden(trail=[], usage={}), comparators={"trail": "x@9"}
    )
    with pytest.raises(ComparatorMismatch):
        asyncio.run(run_driftly(fixture, CountingRunner()))
    assert calls == []


@pytest.mark.parametrize("bad_id", ["", "exact", "exact@", "@1", "has space@1", 7])
def test_comparator_ids_must_be_versioned(bad_id: Any) -> None:
    with pytest.raises(ValueError):
        DriftlyComparator(id=bad_id, matches=lambda expected, actual: True)


def test_unknown_fields_and_non_bool_verdicts_are_rejected() -> None:
    golden = DriftlyGolden(trail=[], usage={})
    observed = DriftlyObserved(trail=[], usage={})
    with pytest.raises(ValueError):
        compare_driftly("case", golden, observed, {"trial": SELECTION})
    with pytest.raises(ValueError):
        compare_driftly("case", golden, observed, pinned={"trial": EXACT.id})
    loose = DriftlyComparator(id="loose@1", matches=cast(Any, lambda expected, actual: 1))
    with pytest.raises(TypeError):
        compare_driftly("case", golden, observed, {"trail": loose})


class StaticRunner:
    def __init__(self, golden: DriftlyGolden) -> None:
        self.golden = golden

    def run(self, fixture: DriftlyFixture) -> DriftlyObserved:
        return DriftlyObserved(
            trail=self.golden.trail, usage=self.golden.usage, graph=self.golden.graph
        )


def test_shared_parity_fixture_produces_the_recorded_result() -> None:
    root = Path(__file__).resolve().parents[2] / "fixtures" / "parity" / "pinned-exact"
    raw = json.loads((root / "fixture.json").read_text())
    observed = json.loads((root / "observed.json").read_text())
    expected = json.loads((root / "result.json").read_text())
    fixture = DriftlyFixture(
        id=raw["id"],
        golden=DriftlyGolden(**raw["golden"]),
        comparators=raw["comparators"],
    )

    class ObservedRunner:
        def run(self, fixture: DriftlyFixture) -> DriftlyObserved:
            return DriftlyObserved(**observed)

    result = asyncio.run(run_driftly(fixture, ObservedRunner()))

    assert result.id == expected["id"]
    assert result.ok == expected["ok"]
    assert result.comparators == expected["comparators"]
    assert [asdict(diff) for diff in result.diffs] == expected["diffs"]


def test_results_compare_by_outcome_and_missing_fields_reach_hooks_as_none() -> None:
    assert compare_driftly(
        "legacy", DriftlyGolden([], {}), DriftlyObserved([], {})
    ) == DriftlyResult("legacy", True)
    seen: list[tuple[Any, Any]] = []
    graph = DriftlyComparator(
        id="graph-null@1", matches=lambda expected, actual: seen.append((expected, actual)) or True
    )
    compare_driftly("case", DriftlyGolden([], {}), DriftlyObserved([], {}), {"graph": graph})
    assert seen == [(None, None)]


def test_exact_comparison_treats_integral_floats_like_integers() -> None:
    result = compare_driftly("case", DriftlyGolden([], {"n": 1}), DriftlyObserved([], {"n": 1.0}))
    assert result.ok


def test_exact_comparison_matches_numbers_the_way_javascript_does() -> None:
    golden = DriftlyGolden([], json.loads('{"n": 100000000000000000000000}'))
    observed = DriftlyObserved([], json.loads('{"n": 1e23}'))
    assert compare_driftly("case", golden, observed).ok
    assert compare_driftly(
        "case", DriftlyGolden([], 9007199254740992), DriftlyObserved([], 9007199254740993)
    ).ok
    assert not compare_driftly(
        "case", DriftlyGolden([], {"n": True}), DriftlyObserved([], {"n": 1})
    ).ok


def test_pins_are_read_before_the_runner_executes() -> None:
    pins = {"trail": EXACT.id}
    fixture = DriftlyFixture(id="pinned", golden=DriftlyGolden([], {}), comparators=pins)

    class PinChanger:
        def run(self, fixture: DriftlyFixture) -> DriftlyObserved:
            pins["trail"] = "other@9"
            return DriftlyObserved([], {})

    assert asyncio.run(run_driftly(fixture, PinChanger())).ok


def test_string_enums_compare_as_their_string_values() -> None:
    from enum import StrEnum

    class Status(StrEnum):
        ALLOW = "allow"

    result = compare_driftly(
        "case",
        DriftlyGolden([{"status": "allow"}], {}),
        DriftlyObserved([{"status": Status.ALLOW}], {}),
    )
    assert result.ok
