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

import { ApiError, NotFoundError } from "../exceptions";
import type { AuthConfig } from "../models/common";
import type { ProjectBudgetItem } from "../models/project";
import {
  ProjectBudgetError,
  type ProjectBudgetGroup,
  type ProjectBudgetMember,
  type ProjectBudgetSplit,
} from "../models/projectBudget";
import {
  ProjectBudgetActionResponseSchema,
  ProjectBudgetGroupListSchema,
  ProjectBudgetGroupSchema,
  ProjectBudgetMembersResponseSchema,
} from "../schemas/projectBudget";
import { ApiRequestHandler } from "../utils/http";
import { activeGroup, resolveAssign } from "../utils/projectBudgetRules";
import { ProjectService } from "./project";
import { mapBudgetError } from "./projectBudgetErrors";

const GROUPS_PATH = "/v1/admin/project-budget-groups";
const BUDGETS_PATH = "/v1/admin/project-budgets";

const enc = (v: string): string => {
  if (!v) throw new Error("path id must not be empty");
  return encodeURIComponent(v);
};

/** Input of `assign`: a total and a duration, with percentages (`categories`) or amounts (`category_amounts`). */
export interface ProjectBudgetAssignInput {
  /** Total budget. May be left out only with `category_amounts`, where the total is their sum. */
  total_amount?: number;
  budget_duration: string;
  /** Percentage per category; an unnamed remainder goes to `platform`. Not with `category_amounts`. */
  categories?: ProjectBudgetSplit;
  /**
   * Amount per category. The total is their sum, and `platform` must be named, since an unnamed
   * part of the total would otherwise be left for it. Not with `categories`.
   */
  category_amounts?: ProjectBudgetSplit;
  /** Group name; defaults to the project name. */
  name?: string;
  /** Optional description; omitted from the request unless given. */
  description?: string;
}

export type ProjectBudgetAssignOutcome =
  | "created"
  | "created_response_lost"
  | "different_budget_exists";

/** Result of `assign`. */
export interface ProjectBudgetAssignResult {
  group: ProjectBudgetGroup;
  outcome: ProjectBudgetAssignOutcome;
}

/**
 * Result of `reset` and `rebalance`. The action was applied whenever a result is returned.
 * `members_error` is set when reading the members failed afterwards ("action applied, members
 * unread"); the members are then empty. `failed_members` are the rows with `sync_status` FAILED.
 */
export interface ProjectBudgetActionResult {
  group: ProjectBudgetGroup;
  members: ProjectBudgetMember[];
  failed_members: ProjectBudgetMember[];
  members_error?: unknown;
}

/** A blank or non-string project name makes no HTTP call. */
const ensureProjectName = (project: unknown): void => {
  if (typeof project !== "string" || project.trim() === "") {
    throw new ProjectBudgetError("invalid_request", "project name must be a non-empty string");
  }
};

const alreadyHasBudget = (project: string, cause?: unknown): ProjectBudgetError =>
  new ProjectBudgetError(
    "already_has_budget",
    `project already has a budget: ${project}. Assign refuses a project that already has a budget. Increase, decrease and set total are not yet available in this SDK.`,
    { project, cause },
  );

const ungroupedMessage = (project: string): string =>
  `project has budgets outside any budget group: ${project}`;

/** No active group: the plain message, or the ungrouped one when budgets were found outside any group. */
const noBudget = (
  project: string,
  budgets: ProjectBudgetItem[] | undefined,
): ProjectBudgetError => {
  if (budgets === undefined) {
    return new ProjectBudgetError("no_budget", `project has no budget: ${project}`, { project });
  }
  const ungrouped = budgets.length > 0;
  return new ProjectBudgetError(
    "no_budget",
    ungrouped ? ungroupedMessage(project) : `project has no budget: ${project}`,
    { project, has_ungrouped_budgets: ungrouped },
  );
};

const hasActive = (items: ProjectBudgetGroup[], project: string): boolean => {
  try {
    activeGroup(items, project);
    return true;
  } catch (error) {
    if (error instanceof ProjectBudgetError && error.kind === "no_budget") return false;
    throw error;
  }
};

/** A 4xx answer other than 409: the platform refused the request, so it has no hidden effect. */
const isDefiniteRefusal = (error: ApiError): boolean =>
  error.statusCode !== undefined &&
  error.statusCode >= 400 &&
  error.statusCode < 500 &&
  error.statusCode !== 409;

/**
 * Project budget operations. Every call first checks that the project exists, then
 * resolves its single active budget group (removed groups stay in the list with
 * `deleted_at` set). A platform 403 maps to `unavailable` (budget management is off) or
 * `access_denied`; other failures propagate unchanged. No role checks are made here.
 */
export class ProjectBudgetGroupService {
  private api: ApiRequestHandler;
  private projects: ProjectService;

  constructor(config: AuthConfig) {
    this.api = new ApiRequestHandler(config);
    this.projects = new ProjectService(config);
  }

  /** GET /v1/admin/project-budget-groups?project_name=: the active group of the project. */
  async getBudget(project: string): Promise<ProjectBudgetGroup> {
    return this.guard(project, () => this.resolve(project));
  }

  /**
   * GET /v1/admin/project-budgets/{budget_id}/members for each category budget of the
   * active group. Rows keep user_id, allocation_mode, allocated_soft_budget,
   * allocated_max_budget, sync_status and budget_id; `FAILED` sync rows are included.
   */
  async getMembers(project: string): Promise<ProjectBudgetMember[]> {
    return this.guard(project, async () => this.readMembers(await this.resolve(project)));
  }

  /** DELETE /v1/admin/project-budget-groups/{group_id} on the active group (soft delete). */
  async remove(project: string): Promise<void> {
    return this.guard(project, async () => {
      const group = await this.resolve(project);
      await this.api.delete<unknown>(`${GROUPS_PATH}/${enc(group.group_id)}`);
    });
  }

  /**
   * POST /v1/admin/project-budget-groups/{group_id}/reset on the active group (no body), then
   * read the members of every category budget. See `ProjectBudgetActionResult` for how a failed
   * member read is reported.
   */
  async reset(project: string): Promise<ProjectBudgetActionResult> {
    return this.guard(project, () => this.act(project, "reset"));
  }

  /** POST .../{group_id}/rebalance on the active group (no body), then read members, as `reset`. */
  async rebalance(project: string): Promise<ProjectBudgetActionResult> {
    return this.guard(project, () => this.act(project, "rebalance"));
  }

  /**
   * Resolve (no_budget: no POST), POST the action once, then read members of the categories the
   * action answered with, one budget at a time. A POST error is thrown as is; an answer that
   * cannot be read is `outcome_unknown` (the action may be applied, `cause` holds the parse error). Once the POST
   * has succeeded the action is applied: a member read that fails is NOT a failed action, so the
   * read error is returned as `members_error` (members and failed_members empty; rows read before
   * the failure are discarded) and the group is still returned.
   */
  private async act(
    project: string,
    action: "reset" | "rebalance",
  ): Promise<ProjectBudgetActionResult> {
    const active = await this.resolve(project);
    const answer = await this.api.post<unknown>(`${GROUPS_PATH}/${enc(active.group_id)}/${action}`);
    const parsed = ProjectBudgetActionResponseSchema.safeParse(answer);
    if (!parsed.success) {
      // The POST succeeded, so the action may be applied: report it, never retry.
      throw new ProjectBudgetError(
        "outcome_unknown",
        `${action} was sent but the response could not be read, it may have been applied: ${project}`,
        { project, cause: parsed.error },
      );
    }
    const group = parsed.data;
    try {
      const members = await this.readMembers(group);
      return {
        group,
        members,
        failed_members: members.filter((m) => m.sync_status === "FAILED"),
      };
    } catch (membersError) {
      return { group, members: [], failed_members: [], members_error: membersError };
    }
  }

  private async readMembers(group: ProjectBudgetGroup): Promise<ProjectBudgetMember[]> {
    const rows: ProjectBudgetMember[] = [];
    for (const category of group.categories ?? []) {
      const response = ProjectBudgetMembersResponseSchema.parse(
        await this.api.get<unknown>(`${BUDGETS_PATH}/${enc(category.budget_id)}/members`),
      );
      rows.push(...response.data);
    }
    return rows;
  }

  /**
   * Create the budget group of a project from a total, a duration and percentages or amounts.
   *
   * Order: local validation (zero HTTP calls on failure), project existence check, active group
   * check (an existing group is refused with `already_has_budget`), then, only when no active
   * group exists, one project-list read for budgets outside any group, then ONE create POST. A
   * listed budget whose category this request names is refused before the POST with
   * `already_has_budget` and `has_ungrouped_budgets` true; budgets in other categories do not
   * block the create. The POST is never retried. A 409 is `already_has_budget`. A 400, 422 or
   * other 4xx answer (except 409) is thrown as the SDK's API error, and a 403 maps to
   * `unavailable` or `access_denied`. When no response arrived or the platform answered 5xx, the
   * groups are read once to tell what happened: `created_response_lost` (the active group matches
   * name, total, duration and category keys), `different_budget_exists` (another active group), or
   * an error `not_found_at_read_time` (nothing there, may still land) / `outcome_unknown` (the read
   * failed too, both errors carried).
   */
  async assign(
    project: string,
    input: ProjectBudgetAssignInput,
  ): Promise<ProjectBudgetAssignResult> {
    return this.guard(project, () => this.createGroup(project, input));
  }

  private async createGroup(
    project: string,
    input: ProjectBudgetAssignInput,
  ): Promise<ProjectBudgetAssignResult> {
    const { total, split } = resolveAssign(
      input.total_amount,
      input.budget_duration,
      input.categories,
      input.category_amounts,
    );
    ensureProjectName(project);
    const name = input.name ?? project;

    await this.readProject(project);
    if (hasActive(await this.readGroups(project), project)) {
      throw alreadyHasBudget(project);
    }
    const requested = Object.keys(split);
    const ungrouped = await this.ungroupedBudgets(project);
    if (ungrouped?.some((budget) => requested.includes(budget.budget_category))) {
      throw new ProjectBudgetError("already_has_budget", ungroupedMessage(project), {
        project,
        has_ungrouped_budgets: true,
      });
    }

    const categories: Record<string, { pct: number }> = {};
    for (const [category, pct] of Object.entries(split)) {
      categories[category] = { pct };
    }
    const body: Record<string, unknown> = {
      project_name: project,
      name,
      total_amount: total,
      budget_duration: input.budget_duration,
      categories,
    };
    if (input.description !== undefined) {
      body.description = input.description;
    }

    try {
      const group = ProjectBudgetGroupSchema.parse(await this.api.post<unknown>(GROUPS_PATH, body));
      return { group, outcome: "created" };
    } catch (createError) {
      if (createError instanceof ApiError) {
        if (createError.statusCode === 409) {
          throw alreadyHasBudget(project, createError);
        }
        if (isDefiniteRefusal(createError)) {
          // 400, 403, 422, feature off ...: the platform answered and refused, nothing was created.
          throw createError;
        }
      }
      return this.settleFailedCreate(project, createError, {
        name,
        total_amount: total,
        budget_duration: input.budget_duration,
        categories: requested,
      });
    }
  }

  /** One read of the groups after a failed create; never posts again. */
  private async settleFailedCreate(
    project: string,
    createError: unknown,
    request: { name: string; total_amount: number; budget_duration: string; categories: string[] },
  ): Promise<ProjectBudgetAssignResult> {
    let items: ProjectBudgetGroup[];
    try {
      items = await this.readGroups(project);
    } catch (readError) {
      throw new ProjectBudgetError("outcome_unknown", `outcome unknown for project ${project}`, {
        project,
        cause: createError,
        causes: [createError, readError],
      });
    }

    let group: ProjectBudgetGroup;
    try {
      group = activeGroup(items, project);
    } catch (error) {
      if (error instanceof ProjectBudgetError && error.kind === "no_budget") {
        throw new ProjectBudgetError(
          "not_found_at_read_time",
          `not found at read time, may still land: ${project}`,
          { project, cause: createError },
        );
      }
      if (error instanceof ProjectBudgetError) {
        throw new ProjectBudgetError(error.kind, error.message, { project, cause: createError });
      }
      throw error;
    }

    // The group answer gives each category's amounts, not the requested percentages, so the
    // match compares the name, total, duration and the category keys.
    const wanted = new Set(request.categories);
    const have = new Set(group.categories.map((c) => c.category));
    const matches =
      group.name === request.name &&
      group.total_amount === request.total_amount &&
      group.budget_duration === request.budget_duration &&
      wanted.size === have.size &&
      [...wanted].every((c) => have.has(c));
    return { group, outcome: matches ? "created_response_lost" : "different_budget_exists" };
  }

  /** Existence check. A 404 here is the project's NotFoundError, and no group call follows it. */
  private async readProject(project: string): Promise<void> {
    ensureProjectName(project);
    try {
      await this.projects.getProjectDetail(project);
    } catch (error) {
      if (error instanceof NotFoundError) {
        throw new NotFoundError("Project", project, {
          response: error.response,
          body: error.body,
          request: error.request,
          headers: error.headers,
        });
      }
      throw error;
    }
  }

  /** Existence check, then the single active group; with none, checks for budgets outside any group. */
  private async resolve(project: string): Promise<ProjectBudgetGroup> {
    await this.readProject(project);
    try {
      return activeGroup(await this.readGroups(project), project);
    } catch (error) {
      if (error instanceof ProjectBudgetError && error.kind === "no_budget") {
        throw noBudget(project, await this.ungroupedBudgets(project));
      }
      throw error;
    }
  }

  /**
   * One project-list read, with budgets, for budgets outside any group. The search term is the
   * technical name: the platform search matches the display name, the technical name and the
   * description, and the exact `name` match below picks the project. Undefined when the read
   * fails, the project is not on the page, or the platform omits budgets: the check cannot decide.
   */
  private async ungroupedBudgets(project: string): Promise<ProjectBudgetItem[] | undefined> {
    try {
      const page = await this.projects.listProjects({
        search: project,
        include_budgets: true,
        per_page: 100,
        page: 0,
      });
      const item = page.data.find((listed) => listed.name === project);
      return item?.budgets ?? undefined;
    } catch {
      return undefined;
    }
  }

  /** Maps a platform failure of a public method to a budget error; budget errors pass through. */
  private async guard<T>(project: string, call: () => Promise<T>): Promise<T> {
    try {
      return await call();
    } catch (error) {
      throw mapBudgetError(error, project);
    }
  }

  /** One read of the group list (removed groups included), validated. */
  private async readGroups(project: string): Promise<ProjectBudgetGroup[]> {
    const list = ProjectBudgetGroupListSchema.parse(
      await this.api.get<unknown>(GROUPS_PATH, { project_name: project }),
    );
    return list.items;
  }
}
