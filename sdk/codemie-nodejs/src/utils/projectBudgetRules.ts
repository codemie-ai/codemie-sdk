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
  type ProjectBudgetGroup,
  ProjectBudgetError,
} from "../models/projectBudget";

const CATEGORIES: readonly ProjectBudgetCategoryName[] = ["platform", "cli", "premium_models"];
const SUM_TOLERANCE = 0.5;
const DURATION_PATTERN = /^[1-9]\d*[smhd]$/;

const invalid = (message: string): ProjectBudgetError =>
  new ProjectBudgetError("invalid_request", message);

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
  const remainder = Math.round((100 - sum) * 1e9) / 1e9;
  if (remainder <= 0) {
    throw invalid(`nothing left for platform: the named categories already take ${sum}%`);
  }
  return { platform: remainder, ...split };
}

/** Validate total and duration for a new budget. Throws ProjectBudgetError (invalid_request). */
export function validateAssign(total: number, duration: string): void {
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
