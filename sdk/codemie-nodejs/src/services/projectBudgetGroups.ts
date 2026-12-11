import { NotFoundError } from "../exceptions";
import type { AuthConfig } from "../models/common";
import type {
  ProjectBudgetGroup,
  ProjectBudgetGroupList,
  ProjectBudgetMember,
  ProjectBudgetMembersResponse,
} from "../models/projectBudget";
import { activeGroup } from "../utils/projectBudgetRules";
import { ApiRequestHandler } from "../utils/http";
import { ProjectService } from "./project";

const GROUPS_PATH = "/v1/admin/project-budget-groups";
const BUDGETS_PATH = "/v1/admin/project-budgets";

const enc = (v: string): string => {
  if (!v) throw new Error("path id must not be empty");
  return encodeURIComponent(v);
};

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
    const group = await this.resolve(project);
    const rows: ProjectBudgetMember[] = [];
    for (const category of group.categories) {
      const response = await this.api.get<ProjectBudgetMembersResponse>(
        `${BUDGETS_PATH}/${enc(category.budget_id)}/members`,
      );
      rows.push(...(response.data ?? []));
    }
    return rows;
  }

  /** DELETE /v1/admin/project-budget-groups/{group_id} on the active group (soft delete). */
  async remove(project: string): Promise<void> {
    const group = await this.resolve(project);
    await this.api.delete<unknown>(`${GROUPS_PATH}/${enc(group.group_id)}`);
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
