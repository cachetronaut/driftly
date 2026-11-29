import { describe, expect, it } from "vitest";
import { runDriftly, vouchrToFixture } from "../src/index.js";

describe("Driftly core", () => {
  it("passes when observed gateway output matches golden fields", async () => {
    const fixture = {
      id: "allow_path",
      golden: {
        trail: [{ stage: "settle", ok: true }],
        usage: { budget_task: { cumulative: { model_cost_usd: 1 } } },
        graph: { nodes: ["run_1:result"] },
      },
    };

    const result = await runDriftly(fixture, {
      run() {
        return fixture.golden;
      },
    });

    expect(result).toEqual({
      id: "allow_path",
      ok: true,
      diffs: [],
      comparators: {
        trail: "driftly.exact@1",
        usage: "driftly.exact@1",
        graph: "driftly.exact@1",
      },
    });
  });

  it("reports readable diffs when gateway output changes", async () => {
    const result = await runDriftly(
      {
        id: "deny_path",
        golden: {
          trail: [{ stage: "authorize", ok: false }],
          usage: {},
        },
      },
      {
        run() {
          return { trail: [{ stage: "reserve", ok: false }], usage: {} };
        },
      },
    );

    expect(result.ok).toBe(false);
    expect(result.diffs[0]?.field).toBe("trail");
  });

  it("converts Vouchr records into Driftly fixtures", () => {
    const fixture = vouchrToFixture({
      runId: "run_1",
      decisions: [{ stage: "settle", ok: true }],
      usage: { budget_task: { cumulative: { model_cost_usd: 1 } } },
      events: [{ id: "event_1" }],
    });

    expect(fixture.id).toBe("run_1");
    expect(fixture.golden.trail).toEqual([{ stage: "settle", ok: true }]);
    expect(fixture.golden.graph).toEqual([{ id: "event_1" }]);
  });
});
