export interface DriftlyGolden {
  readonly trail: unknown;
  readonly usage: unknown;
  readonly graph?: unknown;
}

export type DriftlyField = "trail" | "usage" | "graph";

export const driftlyFields: readonly DriftlyField[] = ["trail", "usage", "graph"];

export interface DriftlyComparator {
  readonly id: string;
  matches(expected: unknown, actual: unknown): boolean;
  diagnose?(expected: unknown, actual: unknown): unknown;
  readonly redact?: boolean;
}

export type DriftlyComparators = Readonly<Partial<Record<DriftlyField, DriftlyComparator>>>;
export type DriftlyPins = Readonly<Partial<Record<DriftlyField, string>>>;

export class ComparatorMismatchError extends Error {
  override readonly name = "ComparatorMismatchError";
}

const COMPARATOR_ID = /^[A-Za-z0-9_.:/-]+@[A-Za-z0-9_.-]+$/;

export function defineComparator(comparator: DriftlyComparator): DriftlyComparator {
  if (typeof comparator.id !== "string" || !COMPARATOR_ID.test(comparator.id)) {
    throw new RangeError(
      `Comparator id must look like name@version, got ${JSON.stringify(comparator.id)}`,
    );
  }
  if (typeof comparator.matches !== "function") {
    throw new TypeError(`Comparator ${comparator.id} needs a matches function`);
  }
  if (comparator.diagnose !== undefined && typeof comparator.diagnose !== "function") {
    throw new TypeError(`Comparator ${comparator.id} diagnose must be a function`);
  }
  return comparator;
}

function snapshot(comparator: DriftlyComparator): DriftlyComparator {
  const checked = defineComparator(comparator);
  const diagnose = checked.diagnose;
  return Object.freeze({
    id: checked.id,
    matches: checked.matches.bind(checked),
    ...(diagnose === undefined ? {} : { diagnose: diagnose.bind(checked) }),
    ...(checked.redact === undefined ? {} : { redact: checked.redact }),
  });
}

export const exactComparator: DriftlyComparator = defineComparator({
  id: "driftly.exact@1",
  matches: (expected, actual) => canonicalize(expected) === canonicalize(actual),
});

export interface DriftlyFixture {
  readonly id: string;
  readonly input?: unknown;
  readonly setup?: unknown;
  readonly golden: DriftlyGolden;
  readonly comparators?: DriftlyPins;
}

export interface DriftlyObserved extends DriftlyGolden {}

export interface DriftlyRunner {
  run(fixture: DriftlyFixture): Promise<DriftlyObserved> | DriftlyObserved;
}

export interface DriftlyDiff {
  readonly field: DriftlyField;
  readonly expected: unknown;
  readonly actual: unknown;
  readonly comparator?: string;
  readonly diagnostics?: unknown;
}

export interface DriftlyResult {
  readonly id: string;
  readonly ok: boolean;
  readonly diffs: readonly DriftlyDiff[];
  readonly comparators?: Readonly<Record<DriftlyField, string>>;
}

export interface VouchrRecordLike {
  readonly runId: string;
  readonly decisions: unknown;
  readonly usage: unknown;
  readonly events?: unknown;
}

export async function runDriftly(
  fixture: DriftlyFixture,
  runner: DriftlyRunner,
  comparators: DriftlyComparators = {},
): Promise<DriftlyResult> {
  const chosen = resolveComparators(comparators, { ...fixture.comparators });
  const observed = await runner.run(fixture);
  return compareResolved(fixture.id, fixture.golden, observed, chosen);
}

export async function runSuite(
  fixtures: readonly DriftlyFixture[],
  runner: DriftlyRunner,
  comparators: DriftlyComparators = {},
): Promise<DriftlyResult[]> {
  const results: DriftlyResult[] = [];
  for (const fixture of fixtures) {
    results.push(await runDriftly(fixture, runner, comparators));
  }
  return results;
}

export function compareDriftly(
  id: string,
  golden: DriftlyGolden,
  observed: DriftlyObserved,
  comparators: DriftlyComparators = {},
  pinned: DriftlyPins = {},
): DriftlyResult {
  return compareResolved(id, golden, observed, resolveComparators(comparators, pinned));
}

function compareResolved(
  id: string,
  golden: DriftlyGolden,
  observed: DriftlyObserved,
  chosen: Readonly<Record<DriftlyField, DriftlyComparator>>,
): DriftlyResult {
  const diffs: DriftlyDiff[] = [];
  for (const field of driftlyFields) {
    const diff = compareField(field, golden[field] ?? null, observed[field] ?? null, chosen[field]);
    if (diff !== undefined) {
      diffs.push(diff);
    }
  }
  return {
    id,
    ok: diffs.length === 0,
    diffs,
    comparators: {
      trail: chosen.trail.id,
      usage: chosen.usage.id,
      graph: chosen.graph.id,
    },
  };
}

export function resolveComparators(
  comparators: DriftlyComparators = {},
  pinned: DriftlyPins = {},
): Record<DriftlyField, DriftlyComparator> {
  for (const field of Object.keys(comparators)) {
    requireField(field);
  }
  for (const field of Object.keys(pinned)) {
    requireField(field);
  }
  const chosen = {
    trail: snapshot(comparators.trail ?? exactComparator),
    usage: snapshot(comparators.usage ?? exactComparator),
    graph: snapshot(comparators.graph ?? exactComparator),
  };
  for (const field of driftlyFields) {
    const wanted = pinned[field];
    if (wanted !== undefined && chosen[field].id !== wanted) {
      throw new ComparatorMismatchError(
        `Fixture pins ${field} to ${wanted}, but the comparator is ${chosen[field].id}`,
      );
    }
  }
  return chosen;
}

export function passed<Result extends { readonly ok: boolean }>(
  results: readonly Result[],
): boolean {
  return results.every((result) => result.ok);
}

export function vouchrToFixture(
  record: VouchrRecordLike,
  input?: unknown,
  setup?: unknown,
): DriftlyFixture {
  return {
    id: record.runId,
    input,
    setup,
    golden: {
      trail: record.decisions,
      usage: record.usage,
      graph: record.events,
    },
  };
}

export function canonicalize(value: unknown): string {
  return JSON.stringify(value, replacer, 0);
}

function requireField(field: string): asserts field is DriftlyField {
  if (!(driftlyFields as readonly string[]).includes(field)) {
    throw new RangeError(
      `Unknown Driftly field ${JSON.stringify(field)}; expected one of ${driftlyFields.join(", ")}`,
    );
  }
}

function compareField(
  field: DriftlyField,
  expected: unknown,
  actual: unknown,
  comparator: DriftlyComparator,
): DriftlyDiff | undefined {
  const verdict: unknown = comparator.matches(expected, actual);
  if (typeof verdict !== "boolean") {
    throw new TypeError(
      `Comparator ${comparator.id} returned ${String(verdict)} instead of a boolean`,
    );
  }
  if (verdict) {
    return undefined;
  }
  return {
    field,
    expected: comparator.redact ? null : expected,
    actual: comparator.redact ? null : actual,
    comparator: comparator.id,
    diagnostics:
      comparator.diagnose === undefined ? null : (comparator.diagnose(expected, actual) ?? null),
  };
}

function replacer(_key: string, value: unknown): unknown {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return value;
  }
  return Object.fromEntries(
    Object.entries(value as Record<string, unknown>)
      .filter(([, entry]) => entry !== undefined)
      .sort(([left], [right]) => (left < right ? -1 : left > right ? 1 : 0)),
  );
}
