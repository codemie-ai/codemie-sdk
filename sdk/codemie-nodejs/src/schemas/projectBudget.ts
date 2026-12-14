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

import { z } from "zod";

// Loose objects keep fields the SDK does not model, so a newer platform does not lose data.

export const ProjectBudgetCategorySchema = z.looseObject({
  budget_id: z.string(),
  category: z.string(),
  max_budget: z.number(),
  soft_budget: z.number(),
  budget_duration: z.string(),
  member_count: z.number(),
  allocated_member_budget_total: z.number(),
  zero_limit_member_count: z.number().optional(),
  provider_sync_status: z.string().nullish(),
  budget_reset_at: z.string().nullish(),
  created_at: z.string().nullish(),
});

export const ProjectBudgetGroupSchema = z.looseObject({
  group_id: z.string(),
  project_name: z.string(),
  name: z.string(),
  budget_duration: z.string(),
  total_amount: z.number(),
  description: z.string().nullish(),
  created_by: z.string(),
  created_at: z.string().nullish(),
  updated_at: z.string().nullish(),
  deleted_at: z.string().nullish(),
  categories: z.array(ProjectBudgetCategorySchema).default([]),
  notification_owner_email: z.string().nullish(),
  soft_limit_notify_once: z.boolean().optional(),
  soft_limit_notification_enabled: z.boolean().optional(),
});

export const ProjectBudgetGroupListSchema = z.looseObject({
  items: z.array(ProjectBudgetGroupSchema),
  total: z.number().default(0),
});

export const ProjectBudgetMemberSchema = z.looseObject({
  user_id: z.string(),
  allocation_mode: z.string(),
  allocated_soft_budget: z.number(),
  allocated_max_budget: z.number(),
  sync_status: z.string().nullable(),
  budget_id: z.string().nullish(),
});

export const ProjectBudgetMembersResponseSchema = z.looseObject({
  data: z.array(ProjectBudgetMemberSchema),
});

/** Response of the reset and rebalance actions: the group as the platform now holds it. */
export const ProjectBudgetActionResponseSchema = ProjectBudgetGroupSchema;
