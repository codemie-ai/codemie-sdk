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

/** Budget category keys accepted by the platform. */
export type ProjectBudgetCategoryName = "platform" | "cli" | "premium_models";

/** Percentage split across categories, keyed by category name. */
export type ProjectBudgetSplit = Partial<Record<ProjectBudgetCategoryName, number>>;

/** One category budget of a project budget group (backend `CategoryBudgetDetailResponse`). */
export interface ProjectBudgetCategory {
  budget_id: string;
  category: string;
  max_budget: number;
  soft_budget: number;
  budget_duration: string;
  member_count: number;
  allocated_member_budget_total: number;
  zero_limit_member_count?: number;
  provider_sync_status?: string | null;
  budget_reset_at?: string | null;
  created_at?: string | null;
}

/** A project budget group (backend `ProjectBudgetGroupResponse`). Removed groups carry `deleted_at`. */
export interface ProjectBudgetGroup {
  group_id: string;
  project_name: string;
  name: string;
  budget_duration: string;
  total_amount: number;
  description?: string | null;
  created_by: string;
  created_at?: string | null;
  updated_at?: string | null;
  deleted_at?: string | null;
  categories: ProjectBudgetCategory[];
  notification_owner_email?: string | null;
  soft_limit_notify_once?: boolean;
  soft_limit_notification_enabled?: boolean;
}

/** List response of the group endpoint (backend `PaginatedProjectBudgetGroupListResponse`); not paged, includes removed groups. */
export interface ProjectBudgetGroupList {
  items: ProjectBudgetGroup[];
  total: number;
}

/** A member allocation (backend `ProjectBudgetMemberAllocationResponse`). `sync_status` is `FAILED` when a member sync failed. */
export interface ProjectBudgetMember {
  user_id: string;
  allocation_mode: string;
  allocated_soft_budget: number;
  allocated_max_budget: number;
  sync_status: string | null;
  budget_id?: string | null;
}

/** Members response (backend `ProjectBudgetMembersResponse`). */
export interface ProjectBudgetMembersResponse {
  data: ProjectBudgetMember[];
}

export type ProjectBudgetErrorKind =
  | "invalid_request"
  | "no_budget"
  | "already_has_budget"
  | "multiple_active_groups"
  | "not_found_at_read_time"
  | "outcome_unknown"
  | "unavailable"
  | "access_denied";

export interface ProjectBudgetErrorOptions {
  project?: string;
  cause?: unknown;
  causes?: unknown[];
  status?: number;
  reason?: string;
  /** true or false when the project's ungrouped budgets were checked; undefined when the check could not decide. */
  has_ungrouped_budgets?: boolean;
}

/**
 * Error raised by the project budget operations; `kind` is the only discriminator.
 * `reason` is the platform's own text (its message, then its details) for the kinds mapped from
 * an HTTP answer. `has_ungrouped_budgets` is undefined when the check for budgets outside any
 * group could not decide, which is not the same as false.
 */
export class ProjectBudgetError extends Error {
  readonly kind: ProjectBudgetErrorKind;
  readonly project?: string;
  readonly cause?: unknown;
  readonly causes?: unknown[];
  readonly status?: number;
  readonly reason?: string;
  readonly has_ungrouped_budgets?: boolean;

  constructor(
    kind: ProjectBudgetErrorKind,
    message: string,
    options: ProjectBudgetErrorOptions = {},
  ) {
    super(message);
    this.name = "ProjectBudgetError";
    this.kind = kind;
    this.project = options.project;
    this.cause = options.cause;
    this.causes = options.causes;
    this.status = options.status;
    this.reason = options.reason;
    this.has_ungrouped_budgets = options.has_ungrouped_budgets;
    Object.setPrototypeOf(this, ProjectBudgetError.prototype);
  }
}
