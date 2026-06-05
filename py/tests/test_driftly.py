from __future__ import annotations

import asyncio

from driftly import (
    DriftlyFixture,
    DriftlyGolden,
    DriftlyObserved,
    passed,
    run_driftly,
    run_suite,
    vouchr_to_fixture,
)


def test_driftly_passes_when_observed_matches_golden() -> None:
    asyncio.run(_assert_driftly_passes_when_observed_matches_golden())


async def _assert_driftly_passes_when_observed_matches_golden() -> None:
    fixture = DriftlyFixture(
        id="allow_path",
        golden=DriftlyGolden(
            trail=[{"stage": "settle", "ok": True}],
            usage={"budget_task": {"cumulative": {"model_cost_usd": 1}}},
            graph={"nodes": ["run_1:result"]},
        ),
    )

    result = await run_driftly(fixture, StaticRunner(fixture.golden))

    assert result.ok
    assert result.diffs == []


def test_driftly_reports_diffs_when_gateway_output_changes() -> None:
    asyncio.run(_assert_driftly_reports_diffs_when_gateway_output_changes())


async def _assert_driftly_reports_diffs_when_gateway_output_changes() -> None:
    result = await run_driftly(
        DriftlyFixture(
            id="deny_path",
            golden=DriftlyGolden(trail=[{"stage": "authorize", "ok": False}], usage={}),
        ),
        StaticRunner(DriftlyGolden(trail=[{"stage": "reserve", "ok": False}], usage={})),
    )

    assert not result.ok
    assert result.diffs[0].field == "trail"


def test_vouchr_to_fixture_uses_record_as_golden() -> None:
    fixture = vouchr_to_fixture(
        {
            "runId": "run_1",
            "decisions": [{"stage": "settle", "ok": True}],
            "usage": {"budget_task": {"cumulative": {"model_cost_usd": 1}}},
            "events": [{"id": "event_1"}],
        }
    )

    assert fixture.id == "run_1"
    assert fixture.golden.trail == [{"stage": "settle", "ok": True}]
    assert fixture.golden.graph == [{"id": "event_1"}]


def test_run_suite_reports_aggregate_pass_state() -> None:
    asyncio.run(_assert_run_suite_reports_aggregate_pass_state())


async def _assert_run_suite_reports_aggregate_pass_state() -> None:
    fixture = DriftlyFixture(id="fixture_1", golden=DriftlyGolden(trail=[], usage={}))
    results = await run_suite([fixture], StaticRunner(fixture.golden))

    assert passed(results)


class StaticRunner:
    def __init__(self, golden: DriftlyGolden) -> None:
        self._golden = golden

    def run(self, fixture: DriftlyFixture) -> DriftlyObserved:
        return DriftlyObserved(
            trail=self._golden.trail,
            usage=self._golden.usage,
            graph=self._golden.graph,
        )
