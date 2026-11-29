import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import {
  ComparatorMismatchError,
  compareDriftly,
  type DriftlyComparator,
  type DriftlyFixture,
  defineComparator,
  exactComparator,
  passed,
  runDriftly,
  runSuite,
} from "../src/index.js";

function words(value: unknown): string[] {
  return String(value)
    .toLowerCase()
    .split(/\s+/)
    .filter((word) => word !== "" && word !== "um" && word !== "uh");
}

const spoken: DriftlyComparator = defineComparator({
  id: "spoken-words@1",
  matches: (expected, actual) => words(expected).join(" ") === words(actual).join(" "),
  diagnose: (expected, actual) => ({
    expected_words: words(expected).length,
    actual_words: words(actual).length,
    missing: [...new Set(words(expected))].filter((word) => !words(actual).includes(word)).length,
  }),
  redact: true,
});

const selection: DriftlyComparator = defineComparator({
  id: "selection-set@2",
  matches: (expected, actual) => {
    const left = new Set(expected as string[]);
    const right = new Set(actual as string[]);
    return left.size === right.size && [...left].every((item) => right.has(item));
  },
  diagnose: (expected, actual) => ({
    missing: (expected as string[]).filter((item) => !(actual as string[]).includes(item)).sort(),
    extra: (actual as string[]).filter((item) => !(expected as string[]).includes(item)).sort(),
  }),
});

const staticRunner = (fixture: DriftlyFixture) => ({ run: () => fixture.golden });

describe("comparators", () => {
  it("tolerates the differences a custom comparator was built for", () => {
    const result = compareDriftly(
      "case",
      { trail: "turn the lights on", usage: ["a", "b"] },
      { trail: "um turn the uh lights on", usage: ["b", "a"] },
      { trail: spoken, usage: selection },
    );

    expect(result.ok).toBe(true);
    expect(result.comparators).toEqual({
      trail: "spoken-words@1",
      usage: "selection-set@2",
      graph: exactComparator.id,
    });
  });

  it("reports diagnostics and redacts raw values when asked", () => {
    const result = compareDriftly(
      "case",
      { trail: "turn the lights on", usage: ["a", "b"] },
      { trail: "turn the lights off", usage: ["a", "c"] },
      { trail: spoken, usage: selection },
    );

    expect(result.diffs).toEqual([
      {
        field: "trail",
        expected: null,
        actual: null,
        comparator: "spoken-words@1",
        diagnostics: { expected_words: 4, actual_words: 4, missing: 1 },
      },
      {
        field: "usage",
        expected: ["a", "b"],
        actual: ["a", "c"],
        comparator: "selection-set@2",
        diagnostics: { missing: ["b"], extra: ["c"] },
      },
    ]);
  });

  it("refuses a fixture pinned to another comparator version before running it", async () => {
    let runs = 0;
    const fixture: DriftlyFixture = {
      id: "pinned",
      golden: { trail: ["a"], usage: {} },
      comparators: { trail: "selection-set@1" },
    };
    const runner = {
      run: () => {
        runs += 1;
        return fixture.golden;
      },
    };

    await expect(runDriftly(fixture, runner, { trail: selection })).rejects.toBeInstanceOf(
      ComparatorMismatchError,
    );
    await expect(runDriftly(fixture, runner)).rejects.toBeInstanceOf(ComparatorMismatchError);
    expect(runs).toBe(0);

    const current: DriftlyFixture = {
      ...fixture,
      comparators: { trail: "selection-set@2", usage: exactComparator.id },
    };
    const results = await runSuite([current], staticRunner(current), { trail: selection });
    expect(results[0]?.ok).toBe(true);
  });

  it.each(["", "exact", "exact@", "@1", "has space@1"])("rejects the comparator id %o", (id) => {
    expect(() => defineComparator({ id, matches: () => true })).toThrow(RangeError);
  });

  it("rejects unknown fields and non-boolean verdicts", () => {
    const golden = { trail: [], usage: {} };
    expect(() =>
      compareDriftly("case", golden, golden, { trial: selection } as unknown as Record<
        string,
        DriftlyComparator
      >),
    ).toThrow(RangeError);
    expect(() =>
      compareDriftly("case", golden, golden, {}, { trial: exactComparator.id } as unknown as Record<
        string,
        string
      >),
    ).toThrow(RangeError);
    const loose = { id: "loose@1", matches: () => 1 as unknown as boolean };
    expect(() => compareDriftly("case", golden, golden, { trail: loose })).toThrow(TypeError);
  });
});

describe("parity", () => {
  it("produces the recorded result for the shared pinned fixture", async () => {
    const root = join(
      import.meta.dirname,
      "..",
      "..",
      "..",
      "..",
      "fixtures",
      "parity",
      "pinned-exact",
    );
    const read = (name: string) => JSON.parse(readFileSync(join(root, name), "utf8"));
    const fixture = read("fixture.json") as DriftlyFixture;
    const observed = read("observed.json");
    const expected = read("result.json");

    const result = await runDriftly(fixture, { run: () => observed });

    expect(result.id).toBe(expected.id);
    expect(result.ok).toBe(expected.ok);
    expect(result.comparators).toEqual(expected.comparators);
    expect(JSON.parse(JSON.stringify(result.diffs))).toEqual(expected.diffs);
  });

  it("hands missing fields to hooks as null and resolves comparators once", async () => {
    const seen: unknown[] = [];
    const graph = defineComparator({
      id: "graph-null@1",
      matches: (expected, actual) => {
        seen.push([expected, actual]);
        return true;
      },
    });
    compareDriftly("case", { trail: [], usage: {} }, { trail: [], usage: {} }, { graph });
    expect(seen).toEqual([[null, null]]);

    const lenient = defineComparator({ id: "lenient@1", matches: () => true });
    const comparators: Record<string, DriftlyComparator> = { trail: lenient };
    const fixture: DriftlyFixture = {
      id: "pinned",
      golden: { trail: [], usage: {} },
      comparators: { trail: "lenient@1" },
    };
    const result = await runDriftly(
      fixture,
      {
        run: () => {
          comparators.trail = defineComparator({ id: "lenient@2", matches: () => true });
          return fixture.golden;
        },
      },
      comparators,
    );
    expect(result.comparators?.trail).toBe("lenient@1");
  });

  it("keeps the comparator it resolved even if the caller mutates it mid-run", async () => {
    const strict = { id: "strict@1", matches: () => false };
    const fixture: DriftlyFixture = {
      id: "pinned",
      golden: { trail: [], usage: {} },
      comparators: { trail: "strict@1" },
    };
    const result = await runDriftly(
      fixture,
      {
        run: () => {
          Object.assign(strict, { id: "strict@2", matches: () => true });
          return fixture.golden;
        },
      },
      { trail: strict },
    );
    expect(result.ok).toBe(false);
    expect(result.comparators?.trail).toBe("strict@1");
  });

  it("stores a diagnose that returns undefined as null", () => {
    const silent = defineComparator({
      id: "silent@1",
      matches: () => false,
      diagnose: () => undefined,
    });
    const result = compareDriftly(
      "case",
      { trail: [], usage: {} },
      { trail: [], usage: {} },
      { graph: silent },
    );
    expect(JSON.parse(JSON.stringify(result.diffs[0]))).toHaveProperty("diagnostics", null);
  });

  it("orders keys that locale comparison would tie", () => {
    const golden = { trail: [], usage: JSON.parse('{"Café":1,"Cafe\\u0301":2}') };
    const observed = { trail: [], usage: JSON.parse('{"Cafe\\u0301":2,"Café":1}') };
    expect(compareDriftly("case", golden, observed).ok).toBe(true);
  });

  it("accepts results that only carry ok in passed", () => {
    expect(passed([{ id: "legacy", ok: true, diffs: [] }])).toBe(true);
  });
});
