import { ApiError, NotFoundError } from "../exceptions";
import type { AuthConfig } from "../models/common";
import {
  ProjectBudgetError,
  type ProjectBudgetGroup,
  type ProjectBudgetGroupList,
  type ProjectBudgetMember,
  type ProjectBudgetMembersResponse,
  type ProjectBudgetSplit,
} from "../models/projectBudget";
import { activeGroup, resolveSplit, validateAssign } from "../utils/projectBudgetRules";
import { ApiRequestHandler } from "../utils/http";
import { ProjectService } from "./project";

const GROUPS_PATH = "/v1/admin/project-budget-groups";
const BUDGETS_PATH = "/v1/admin/project-budgets";

const enc = (v: string): string => {
  if (!v) throw new Error("path id must not be empty");
  return encodeURIComponent(v);
};

/** Input of `assign`: a total, a duration and optional percentages; no amounts. */
export interface ProjectBudgetAssignInput {
  total_amount: number;
  budget_duration: string;
  /** Percentage per category; an unnamed remainder goes to `platform`. */
  categories?: ProjectBudgetSplit;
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

const alreadyHasBudget = (project: string, cause?: unknown): ProjectBudgetError =>
  new ProjectBudgetError(
    "already_has_budget",
    `project already has a budget: ${project}. Increase, decrease and set total are not yet available in this SDK, and phase-1 assign refuses an existing group`,
    { project, cause },
  );

/**
 * Project budget operations. Every call first checks that the project exists, then
 * resolves its single active budget group (removed groups stay in the list with
 * `deleted_at` set). Platform failures (403, feature off, ...) propagate unchanged
 * as the SDK's API error; no role checks are made here.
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
    return this.resolve(project);
  }

  /**
   * GET /v1/admin/project-budgets/{budget_id}/members for each category budget of the
   * active group. Rows keep user_id, allocation_mode, allocated_soft_budget,
   * allocated_max_budget, sync_status and budget_id; `FAILED` sync rows are included.
   */
  async getMembers(project: string): Promise<ProjectBudgetMember[]> {
    return this.readMembers(await this.resolve(project));
  }

  /** DELETE /v1/admin/project-budget-groups/{group_id} on the active group (soft delete). */
  async remove(project: string): Promise<void> {
    const group = await this.resolve(project);
    await this.api.delete<unknown>(`${GROUPS_PATH}/${enc(group.group_id)}`);
  }

  /**
   * POST /v1/admin/project-budget-groups/{group_id}/reset on the active group (no body), then
   * read the members of every category budget. See `ProjectBudgetActionResult` for how a failed
   * member read is reported.
   */
  async reset(project: string): Promise<ProjectBudgetActionResult> {
    return this.act(project, "reset");
  }

  /** POST .../{group_id}/rebalance on the active group (no body), then read members, as `reset`. */
  async rebalance(project: string): Promise<ProjectBudgetActionResult> {
    return this.act(project, "rebalance");
  }

  /**
   * Resolve (no_budget: no POST), POST the action once, then read members of the categories the
   * action answered with, one budget at a time. A POST error propagates unchanged. Once the POST
   * has succeeded the action is applied: a member read that fails is NOT a failed action, so the
   * read error is returned as `members_error` (members and failed_members empty; rows read before
   * the failure are discarded) and the group is still returned.
   */
  private async act(
    project: string,
    action: "reset" | "rebalance",
  ): Promise<ProjectBudgetActionResult> {
    const active = await this.resolve(project);
    const group = await this.api.post<ProjectBudgetGroup>(
      `${GROUPS_PATH}/${enc(active.group_id)}/${action}`,
    );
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
      const response = await this.api.get<ProjectBudgetMembersResponse>(
        `${BUDGETS_PATH}/${enc(category.budget_id)}/members`,
      );
      rows.push(...(response.data ?? []));
    }
    return rows;
  }

  /**
   * Create the budget group of a project from a total, a duration and percentages.
   *
   * Order: local validation (zero HTTP calls on failure), project existence check, active group
   * check (an existing group is refused with `already_has_budget`), then ONE create POST. The
   * POST is never retried. When it fails for any reason other than 409, the groups are read once
   * to tell what happened: `created_response_lost` (the active group matches name, total,
   * duration and category keys), `different_budget_exists` (another active group), or an error
   * `not_found_at_read_time` (nothing there, may still land) / `outcome_unknown` (the read failed
   * too, both errors carried).
   */
  async assign(
    project: string,
    input: ProjectBudgetAssignInput,
  ): Promise<ProjectBudgetAssignResult> {
    validateAssign(input.total_amount, input.budget_duration);
    const split = resolveSplit(input.categories);
    const name = input.name ?? project;

    if (await this.hasActiveGroup(project)) {
      throw alreadyHasBudget(project);
    }

    const categories: Record<string, { pct: number }> = {};
    for (const [category, pct] of Object.entries(split)) {
      categories[category] = { pct };
    }
    const body: Record<string, unknown> = {
      project_name: project,
      name,
      total_amount: input.total_amount,
      budget_duration: input.budget_duration,
      categories,
    };
    if (input.description !== undefined) {
      body.description = input.description;
    }

    try {
      const group = await this.api.post<ProjectBudgetGroup>(GROUPS_PATH, body);
      return { group, outcome: "created" };
    } catch (createError) {
      if (createError instanceof ApiError && createError.statusCode === 409) {
        throw alreadyHasBudget(project, createError);
      }
      return this.settleFailedCreate(project, createError, {
        name,
        total_amount: input.total_amount,
        budget_duration: input.budget_duration,
        categories: Object.keys(split),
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
      const list = await this.api.get<ProjectBudgetGroupList>(GROUPS_PATH, {
        project_name: project,
      });
      items = list.items ?? [];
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

  /** Existence check, then whether the project has an active group (no_budget means none). */
  private async hasActiveGroup(project: string): Promise<boolean> {
    try {
      await this.resolve(project);
      return true;
    } catch (error) {
      if (error instanceof ProjectBudgetError && error.kind === "no_budget") {
        return false;
      }
      throw error;
    }
  }

  /** Existence check first (no group call for an unknown project), then the active group. */
  private async resolve(project: string): Promise<ProjectBudgetGroup> {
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
    const list = await this.api.get<ProjectBudgetGroupList>(GROUPS_PATH, {
      project_name: project,
    });
    return activeGroup(list.items ?? [], project);
  }
}
