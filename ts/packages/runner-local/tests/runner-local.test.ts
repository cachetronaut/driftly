import { describe, expect, it } from "vitest";
import { passed, runSuite } from "../src/index.js";

describe("Driftly runner-local", () => {
  it("runs fixture suites and reports aggregate pass state", async () => {
    const results = await runSuite(
      [
        {
          id: "fixture_1",
          golden: { trail: [], usage: {} },
        },
      ],
      {
        run() {
          return { trail: [], usage: {} };
        },
      },
    );

    expect(passed(results)).toBe(true);
  });
});
