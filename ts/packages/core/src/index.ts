export interface DriftlyGolden {
  readonly trail: unknown;
  readonly usage: unknown;
  readonly graph?: unknown;
}

export interface DriftlyFixture {
  readonly id: string;
  readonly input?: unknown;
  readonly setup?: unknown;
  readonly golden: DriftlyGolden;
}

export interface DriftlyObserved extends DriftlyGolden {}

export interface DriftlyRunner {
  run(fixture: DriftlyFixture): Promise<DriftlyObserved> | DriftlyObserved;
}

export interface DriftlyDiff {
  readonly field: keyof DriftlyGolden;
  readonly expected: unknown;
  readonly actual: unknown;
}

export interface DriftlyResult {
  readonly id: string;
  readonly ok: boolean;
  readonly diffs: readonly DriftlyDiff[];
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
): Promise<DriftlyResult> {
  const observed = await runner.run(fixture);
  return compareDriftly(fixture.id, fixture.golden, observed);
}

export function compareDriftly(
  id: string,
  golden: DriftlyGolden,
  observed: DriftlyObserved,
): DriftlyResult {
  const diffs: DriftlyDiff[] = [];
  compareField(diffs, "trail", golden.trail, observed.trail);
  compareField(diffs, "usage", golden.usage, observed.usage);
  compareField(diffs, "graph", golden.graph, observed.graph);
  return { id, ok: diffs.length === 0, diffs };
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

function compareField(
  diffs: DriftlyDiff[],
  field: keyof DriftlyGolden,
  expected: unknown,
  actual: unknown,
): void {
  if (canonicalize(expected) !== canonicalize(actual)) {
    diffs.push({ field, expected, actual });
  }
}

function replacer(_key: string, value: unknown): unknown {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return value;
  }
  return Object.fromEntries(
    Object.entries(value as Record<string, unknown>)
      .filter(([, entry]) => entry !== undefined)
      .sort(([left], [right]) => left.localeCompare(right)),
  );
}
