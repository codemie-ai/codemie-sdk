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

export interface ProjectCounters {
  assistants_count: number;
  workflows_count: number;
  integrations_count: number;
  datasources_count: number;
  skills_count: number;
}

export interface ProjectMember {
  user_id: string;
  is_project_admin: boolean;
  date?: string | null;
}

/** Annotations every money figure carries: it may be truncated or dimension-incomplete. */
export interface SpendAnnotations {
  spend_unavailable?: boolean;
  spend_partial?: boolean;
  spend_missing_amount?: number | null;
}

/** Compact spending summary on a list item; present only when `include_spending` was requested and allowed. */
export interface ProjectSpendingSummary extends SpendAnnotations {
  current_spending?: number | null;
  budget_limit?: number | null;
  total_percent?: number | null;
}

/** Full spending detail on a project detail response. */
export interface ProjectSpendingDetail extends SpendAnnotations {
  current_spending?: number | null;
  budget_reset_at?: string | null;
  time_until_reset?: string | null;
  budget_limit?: number | null;
  total?: number | null;
}

export interface SpendingWidgetColumn {
  id: string;
  label: string;
  type: string;
  format?: string | null;
  description?: string;
}

export interface SpendingWidgetRow extends SpendAnnotations {
  budget_id: string;
  budget_category?: string | null;
  /** False for a category removed during a budget period that is still open. */
  is_assigned?: boolean;
  current_spending?: number | null;
  budget_reset_at?: string | null;
  time_until_reset?: string | null;
  budget_limit?: number | null;
  total?: number | null;
}

export interface SpendingWidgetData {
  columns: SpendingWidgetColumn[];
  rows: SpendingWidgetRow[];
}

export interface ProjectSpendingWidget {
  data: SpendingWidgetData;
}

export interface ProjectBudgetItem extends SpendAnnotations {
  budget_id: string;
  name: string;
  budget_category: string;
  soft_budget: number;
  max_budget: number;
  budget_duration: string;
  budget_reset_at?: string | null;
  provider_sync_status?: string | null;
  member_count: number;
  allocated_member_budget_total: number;
  current_spending?: number | null;
}

export interface ProjectListItem {
  name: string;
  display_name?: string | null;
  description?: string | null;
  project_type: string;
  created_by?: string | null;
  user_count: number;
  admin_count: number;
  created_at?: string | null;
  counters?: ProjectCounters | null;
  cost_center_id?: string | null;
  cost_center_name?: string | null;
  /** Present only when `include_spending` was requested and the caller may see spend. `undefined` and `null` both mean not provided, never zero spend. */
  spending?: ProjectSpendingSummary | null;
  /** Present only when `include_budgets` was requested. `undefined` and `null` both mean not provided, never an empty list. */
  budgets?: ProjectBudgetItem[] | null;
  chargeback_enabled?: boolean;
  chargeback_attribution?: string;
  cli_analytics_enabled?: boolean | null;
}

export interface ProjectPaginationInfo {
  total: number;
  page: number;
  per_page: number;
}

export interface PaginatedProjectList {
  data: ProjectListItem[];
  pagination: ProjectPaginationInfo;
}

export interface ProjectDetail {
  name: string;
  display_name?: string | null;
  description?: string | null;
  project_type: string;
  created_by?: string | null;
  user_count: number;
  admin_count: number;
  created_at?: string | null;
  cost_center_id?: string | null;
  cost_center_name?: string | null;
  members: ProjectMember[];
  enforce_member_spend_limits?: boolean;
  chargeback_enabled?: boolean;
  allowed_models?: string[] | null;
  default_model?: string | null;
  chargeback_attribution?: string;
  cli_analytics_enabled?: boolean | null;
  /** Present only when `include_spending` was requested and the caller may see spend; absent means not provided. */
  spending?: ProjectSpendingDetail | null;
  spending_widget?: ProjectSpendingWidget | null;
}

export interface ProjectCreateRequest {
  name: string;
  /** Max 150 characters. */
  display_name?: string;
  description?: string;
  cost_center_id?: string;
  cli_analytics_enabled?: boolean;
}

export interface ProjectCreateResponse {
  name: string;
  display_name?: string | null;
  description?: string | null;
  project_type: string;
  created_by: string;
  created_at: string;
  cost_center_id?: string | null;
  cost_center_name?: string | null;
  enforce_member_spend_limits?: boolean;
  chargeback_attribution?: string;
  cli_analytics_enabled?: boolean | null;
}

export type ProjectUpdateResponse = ProjectCreateResponse;

/** Body of the allowed-models update; a value for `allowed_models` needs a default model, stored or passed. */
export interface ProjectAllowedModelsUpdateRequest {
  allowed_models?: string[];
  default_model?: string;
}

/** Project model settings after an update or a reset. */
export interface ProjectAllowedModelsResponse {
  name: string;
  display_name?: string | null;
  description?: string | null;
  project_type: string;
  created_by: string;
  created_at: string;
  cost_center_id?: string | null;
  cost_center_name?: string | null;
  allowed_models?: string[] | null;
  default_model?: string | null;
}

export interface ProjectUpdateRequest {
  name?: string;
  /** Max 150 characters. */
  display_name?: string;
  description?: string;
  clear_description?: boolean;
  cost_center_id?: string;
  clear_cost_center?: boolean;
  enforce_member_spend_limits?: boolean;
  chargeback_attribution?: string;
  cli_analytics_enabled?: boolean;
}

export interface ProjectOwnershipUpdateResponse {
  name: string;
  created_by: string;
  message: string;
}

export interface ProjectDeleteResponse {
  message: string;
  name: string;
}

export interface ProjectAssignmentResponse {
  message: string;
  user_id: string;
  project_name: string;
  is_project_admin?: boolean | null;
}

export interface BulkAssignmentUserItem {
  user_id: string;
  is_project_admin: boolean;
}

export interface BulkAssignmentResultItem {
  user_id: string;
  action: "assigned" | "updated" | "removed";
  is_project_admin?: boolean | null;
}

export interface BulkAssignmentResponse {
  message: string;
  project_name: string;
  total: number;
  results: BulkAssignmentResultItem[];
}

export interface CsvImportRowResult {
  email: string;
  role: string;
  error?: string | null;
}

export interface CsvImportValidationResponse {
  users: CsvImportRowResult[];
}

export interface ListProjectsOptions {
  search?: string;
  page?: number;
  per_page?: number;
  include_counters?: boolean;
  include_budgets?: boolean;
  has_assigned_budgets?: boolean;
  /** Add a compact spending summary per project; sent only when true. */
  include_spending?: boolean;
  /** Only projects with an assigned budget in this category. */
  budget_category?: "platform" | "cli" | "premium_models";
  sort_by?: "name" | "created_at";
  sort_order?: "asc" | "desc";
  /** Only projects assigned to any of these cost centers (UUIDs); sent as repeated query params. */
  cost_center_ids?: string[];
}
