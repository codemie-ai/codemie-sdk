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

import {
  type ProjectBudgetCategoryName,
  ProjectBudgetError,
  type ProjectBudgetGroup,
} from "../models/projectBudget";

const CATEGORIES: readonly ProjectBudgetCategoryName[] = ["platform", "cli", "premium_models"];
const SUM_TOLERANCE = 0.5;
const AMOUNT_TOLERANCE = 0.01;
const DURATION_PATTERN = /^[1-9]\d*[smhd]$/;

const invalid = (message: string): ProjectBudgetError =>
  new ProjectBudgetError("invalid_request", message);

/** Rounds to nine decimals, which removes float noise from sums and percentages. */
const round9 = (value: number): number => Math.round(value * 1e9) / 1e9;

/**
 * Resolve a percentage split. No split means 100% platform; an unnamed remainder goes to platform;
 * when platform is named the percentages must sum to 100 within 0.5. Categories at 0 are left out.
 * Throws ProjectBudgetError (invalid_request).
 */
export function resolveSplit(categories?: Record<string, number> | null): Record<string, number> {
  const named = Object.entries(categories ?? {});
  if (named.length === 0) {
    return { platform: 100 };
  }
  for (const [name, pct] of named) {
    if (!(CATEGORIES as readonly string[]).includes(name)) {
      throw invalid(`unknown category: ${name} (expected one of ${CATEGORIES.join(", ")})`);
    }
    if (typeof pct !== "number" || !Number.isFinite(pct)) {
      throw invalid(`percentage for ${name} must be finite`);
    }
    if (pct < 0 || pct > 100) {
      throw invalid(`percentage for ${name} must be between 0 and 100`);
    }
  }
  const split: Record<string, number> = {};
  for (const [name, pct] of named) {
    if (pct > 0 || name === "platform") {
      split[name] = pct;
    }
  }
  const sum = named.reduce((acc, [, pct]) => acc + pct, 0);
  if ("platform" in (categories ?? {})) {
    if (!(split.platform > 0)) {
      throw invalid("platform must be greater than 0");
    }
    if (Math.abs(sum - 100) > SUM_TOLERANCE) {
      throw invalid(`category percentages must sum to 100 (within ${SUM_TOLERANCE}), got ${sum}`);
    }
    return split;
  }
  const remainder = round9(100 - sum);
  if (remainder <= 0) {
    throw invalid(`nothing left for platform: the named categories already take ${sum}%`);
  }
  return { platform: remainder, ...split };
}

/**
 * Resolve a split given as percentages or as amounts (not both). Amounts are the only source of
 * the total when given: it is their sum, and a given total must match that sum within one cent.
 * Each amount becomes a percentage of the sum, then goes through `resolveSplit`, so the same
 * rules apply. An empty amount map is treated as absent by the caller.
 */
export function resolveAmounts(
  totalAmount: number | undefined,
  categoryAmounts: Record<string, number>,
  categories?: Record<string, number> | null,
): { total: number; split: Record<string, number> } {
  if (Object.keys(categories ?? {}).length > 0) {
    throw invalid("category_amounts and categories are mutually exclusive: give one of them");
  }
  const entries = Object.entries(categoryAmounts);
  for (const [name, amount] of entries) {
    if (!(CATEGORIES as readonly string[]).includes(name)) {
      throw invalid(`unknown category: ${name} (expected one of ${CATEGORIES.join(", ")})`);
    }
    if (typeof amount !== "number" || !Number.isFinite(amount)) {
      throw invalid(`amount for ${name} must be finite`);
    }
    if (amount <= 0) {
      throw invalid(`amount for ${name} must be positive`);
    }
  }
  const rawSum = entries.reduce((acc, [, amount]) => acc + amount, 0);
  if (!Number.isFinite(rawSum)) {
    throw invalid("total must be finite");
  }
  const sum = round9(rawSum);
  let total = sum;
  if (totalAmount !== undefined) {
    if (typeof totalAmount !== "number" || !Number.isFinite(totalAmount)) {
      throw invalid("total must be finite");
    }
    if (Math.abs(round9(totalAmount - sum)) > AMOUNT_TOLERANCE) {
      throw invalid(`total ${totalAmount} does not match the sum of the amounts ${sum}`);
    }
    total = totalAmount;
  }
  if (!("platform" in categoryAmounts)) {
    throw invalid(
      "nothing left for platform: name platform among the amounts, the total is their sum",
    );
  }
  const percentages = Object.fromEntries(
    entries.map(([name, amount]) => [name, round9((amount / rawSum) * 100)]),
  );
  return { total, split: resolveSplit(percentages) };
}

/**
 * Validate and resolve an assign request: amounts when given (the total then comes from them),
 * otherwise a total with percentages. Throws ProjectBudgetError (invalid_request).
 */
export function resolveAssign(
  totalAmount: number | undefined,
  duration: string,
  categories?: Record<string, number> | null,
  categoryAmounts?: Record<string, number> | null,
): { total: number; split: Record<string, number> } {
  if (categoryAmounts && Object.keys(categoryAmounts).length > 0) {
    const resolved = resolveAmounts(totalAmount, categoryAmounts, categories);
    validateAssign(resolved.total, duration);
    return resolved;
  }
  validateAssign(totalAmount, duration);
  return { total: totalAmount, split: resolveSplit(categories) };
}

/** Validate total and duration for a new budget. Throws ProjectBudgetError (invalid_request). */
export function validateAssign(
  total: number | undefined,
  duration: string,
): asserts total is number {
  if (typeof total !== "number" || !Number.isFinite(total)) {
    throw invalid("total must be finite");
  }
  if (total <= 0) {
    throw invalid("total must be positive");
  }
  if (typeof duration !== "string" || !DURATION_PATTERN.test(duration)) {
    throw invalid(
      `duration must match ${DURATION_PATTERN.source} (for example 30d), got "${duration}"`,
    );
  }
}

/**
 * Pick the active group (`deleted_at` unset) from a list that also holds removed groups.
 * None: no_budget ("project has no budget"). Two or more: multiple_active_groups.
 */
export function activeGroup(items: ProjectBudgetGroup[], project: string): ProjectBudgetGroup {
  const active = items.filter((g) => g.deleted_at === null || g.deleted_at === undefined);
  if (active.length === 0) {
    throw new ProjectBudgetError("no_budget", `project has no budget: ${project}`, { project });
  }
  if (active.length > 1) {
    throw new ProjectBudgetError(
      "multiple_active_groups",
      `project ${project} has ${active.length} active budget groups (expected one)`,
      { project },
    );
  }
  return active[0];
}
