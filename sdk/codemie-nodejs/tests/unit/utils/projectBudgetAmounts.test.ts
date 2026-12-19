// Copyright 2026 EPAM Systems, Inc. ("EPAM")
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "@jest/globals";
import { ProjectBudgetError } from "../../../src/models/projectBudget";
import { resolveAssign } from "../../../src/utils/projectBudgetRules";

interface AmountsCase {
  name: string;
  total: number | string | null;
  categories: Record<string, number | string> | null;
  category_amounts: Record<string, number | string> | null;
  expect: { total?: number; split?: Record<string, number>; error?: string };
}

// JSON cannot hold NaN or Infinity: the case table writes them as strings.
const SPECIAL_NUMBERS: Record<string, number> = {
  NaN: Number.NaN,
  Infinity: Number.POSITIVE_INFINITY,
  "-Infinity": Number.NEGATIVE_INFINITY,
};
const num = (value: number | string): number =>
  typeof value === "string" ? SPECIAL_NUMBERS[value] : value;
const numbers = (record: Record<string, number | string> | null): Record<string, number> | null =>
  record ? Object.fromEntries(Object.entries(record).map(([k, v]) => [k, num(v)])) : null;

const cases: AmountsCase[] = JSON.parse(
  readFileSync(
    path.resolve(__dirname, "../../../../shared-test-cases/project-budget-amounts.json"),
    "utf-8",
  ),
);

describe("shared amounts case table", () => {
  it("is not empty", () => {
    expect(cases.length).toBeGreaterThan(0);
  });

  describe.each(cases)("$name", (c) => {
    it("resolves or rejects as expected", () => {
      const run = () =>
        resolveAssign(
          c.total === null ? undefined : num(c.total),
          numbers(c.categories),
          numbers(c.category_amounts),
        );

      if (c.expect.error === undefined) {
        const result = run();
        if (c.expect.total !== undefined) {
          expect(result.total).toBe(c.expect.total);
        }
        expect(result.split).toEqual(c.expect.split);
        return;
      }
      let thrown: unknown;
      try {
        run();
      } catch (e) {
        thrown = e;
      }
      expect(thrown).toBeInstanceOf(ProjectBudgetError);
      expect((thrown as ProjectBudgetError).kind).toBe("invalid_request");
      expect((thrown as ProjectBudgetError).message).toContain(c.expect.error);
    });
  });
});

describe("amounts that overflow", () => {
  it("rejects an amount sum that is not finite", () => {
    expect(() => resolveAssign(undefined, null, { platform: 1e308, cli: 1e308 })).toThrow(
      expect.objectContaining({ kind: "invalid_request", message: "total must be finite" }),
    );
  });
});

describe("a category too small to keep", () => {
  it("is refused by name when its share underflows before rounding, not dropped", () => {
    let thrown: unknown;
    try {
      resolveAssign(undefined, null, { platform: 1e300, cli: 1e-300 });
    } catch (e) {
      thrown = e;
    }
    expect(thrown).toBeInstanceOf(ProjectBudgetError);
    expect((thrown as ProjectBudgetError).kind).toBe("invalid_request");
    expect((thrown as ProjectBudgetError).message).toContain(
      "amount for cli is too small to represent",
    );
  });
});
