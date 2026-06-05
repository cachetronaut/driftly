import type { DriftlyFixture, DriftlyResult, DriftlyRunner } from "@driftly/core";
import { runDriftly } from "@driftly/core";

export async function runSuite(
  fixtures: readonly DriftlyFixture[],
  runner: DriftlyRunner,
): Promise<readonly DriftlyResult[]> {
  const results: DriftlyResult[] = [];
  for (const fixture of fixtures) {
    results.push(await runDriftly(fixture, runner));
  }
  return results;
}

export function passed(results: readonly DriftlyResult[]): boolean {
  return results.every((result) => result.ok);
}
