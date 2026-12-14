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

import { beforeEach, describe, expect, it, jest } from "@jest/globals";
import { KeycloakCredentials } from "../../../src/auth/credentials";
import { CodeMieClient } from "../../../src/client/client";
import { ApiError, NotFoundError } from "../../../src/exceptions";
import { ProjectBudgetError } from "../../../src/models/projectBudget";
import {
  type ProjectBudgetAssignInput,
  ProjectBudgetGroupService,
} from "../../../src/services/projectBudgetGroups";
import { ApiRequestHandler } from "../../../src/utils/http";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));
jest.mock("../../../src/auth/credentials");

const GROUPS = "/v1/admin/project-budget-groups";

const category = (budget_id: string, name: string) => ({
  budget_id,
  category: name,
  max_budget: 10,
  soft_budget: 8,
  budget_duration: "30d",
  member_count: 1,
  allocated_member_budget_total: 5,
});

const group = (group_id: string, extra: Record<string, unknown> = {}) => ({
  group_id,
  project_name: "p",
  name: "g",
  budget_duration: "30d",
  total_amount: 100,
  created_by: "u",
  categories: [category(`${group_id}-b1`, "platform"), category(`${group_id}-b2`, "cli")],
  ...extra,
});

const member = (user_id: string, budget_id: string) => ({
  user_id,
  allocation_mode: "auto",
  allocated_soft_budget: 1,
  allocated_max_budget: 2,
  sync_status: null,
  budget_id,
});

/** Await a promise that must reject and hand back the rejection. */
// biome-ignore lint/suspicious/noExplicitAny: callers read arbitrary error fields
async function caught(promise: Promise<unknown>): Promise<any> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("expected the call to reject");
}

/** A 403 that the platform did not tie to budget management is access_denied, with the original as cause. */
const expectAccessDenied = (err: unknown, denied: unknown): void => {
  expect(err).toBeInstanceOf(ProjectBudgetError);
  expect((err as ProjectBudgetError).kind).toBe("access_denied");
  expect((err as ProjectBudgetError).status).toBe(403);
  expect((err as ProjectBudgetError).cause).toBe(denied);
};

describe("ProjectBudgetGroupService", () => {
  const config = { apiDomain: "https://api.example.com", token: "t" };
  let service: ProjectBudgetGroupService;
  // biome-ignore lint/suspicious/noExplicitAny: loose test double of ApiRequestHandler
  let api: any;

  /** Route GET calls: project detail answers, list answers. */
  const routeGets = (items: unknown[], detail: unknown = { name: "p", members: [] }) => {
    api.get.mockImplementation(async (url: string) => {
      if (url.startsWith("/v1/projects/")) {
        if (detail instanceof Error) throw detail;
        return detail;
      }
      if (url === GROUPS) return { items, total: items.length };
      throw new Error(`unexpected GET ${url}`);
    });
  };

  const callsTo = (prefix: string) =>
    api.get.mock.calls.filter((c: unknown[]) => String(c[0]).startsWith(prefix));

  beforeEach(() => {
    api = { get: jest.fn(), post: jest.fn(), put: jest.fn(), patch: jest.fn(), delete: jest.fn() };
    (ApiRequestHandler as unknown as jest.Mock).mockImplementation(() => api);
    service = new ProjectBudgetGroupService(config);
  });

  describe("getBudget", () => {
    it("checks the project, lists groups by encoded project_name and returns the active one", async () => {
      routeGets([group("old", { deleted_at: "2026-01-01T00:00:00Z" }), group("live")]);

      const result = await service.getBudget("p");

      expect(result.group_id).toBe("live");
      expect(api.get.mock.calls[0][0]).toBe("/v1/projects/p");
      expect(api.get).toHaveBeenCalledWith(GROUPS, { project_name: "p" });
    });

    it("reports no_budget when the only group is removed", async () => {
      routeGets([group("old", { deleted_at: "2026-01-01T00:00:00Z" })]);

      const err = await caught(service.getBudget("p"));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("no_budget");
      expect(err.message).toContain("project has no budget");
      expect(err.message).toContain("p");
    });

    it("reports multiple_active_groups for two active groups", async () => {
      routeGets([group("a"), group("b")]);

      const err = await caught(service.getBudget("p"));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("multiple_active_groups");
    });

    it("makes no group call for an unknown project and names the project", async () => {
      routeGets([group("live")], new NotFoundError("Resource", "/v1/projects/ghost"));

      const err = await caught(service.getBudget("ghost"));

      expect(err).toBeInstanceOf(NotFoundError);
      expect(err.statusCode).toBe(404);
      expect(err.message).toContain("Project");
      expect(err.message).toContain("ghost");
      expect(callsTo(GROUPS)).toHaveLength(0);
    });

    it("maps an API 403 from the list to access_denied", async () => {
      const denied = new ApiError("Access denied", 403, { error: { message: "Access denied" } });
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        throw denied;
      });

      const err = await caught(service.getBudget("p"));

      expectAccessDenied(err, denied);
    });

    it("maps a non-404 project detail 403 to access_denied with no group call", async () => {
      const denied = new ApiError("Feature not available", 403);
      routeGets([], denied);

      const err = await caught(service.getBudget("p"));

      expectAccessDenied(err, denied);
      expect(callsTo(GROUPS)).toHaveLength(0);
    });
  });

  describe("getMembers", () => {
    it("reads members of each category budget of the active group", async () => {
      api.get.mockImplementation(async (url: string, ...rest: unknown[]) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        if (url === GROUPS)
          return { items: [group("old", { deleted_at: "x" }), group("live")], total: 2 };
        if (url === "/v1/admin/project-budgets/live-b1/members")
          return { data: [member("u1", "live-b1")] };
        if (url === "/v1/admin/project-budgets/live-b2/members")
          return { data: [{ ...member("u2", "live-b2"), sync_status: "FAILED" }] };
        throw new Error(`unexpected GET ${url} ${rest}`);
      });

      const rows = await service.getMembers("p");

      expect(rows).toEqual([
        member("u1", "live-b1"),
        { ...member("u2", "live-b2"), sync_status: "FAILED" },
      ]);
      expect(callsTo("/v1/admin/project-budgets/")).toHaveLength(2);
    });

    it("returns an empty list for a group without categories", async () => {
      routeGets([group("live", { categories: [] })]);

      expect(await service.getMembers("p")).toEqual([]);
    });

    it("reports no_budget before any member read", async () => {
      routeGets([]);

      const err = await caught(service.getMembers("p"));

      expect(err.kind).toBe("no_budget");
      expect(callsTo("/v1/admin/project-budgets/")).toHaveLength(0);
    });
  });

  describe("remove", () => {
    it("deletes the active group by encoded id and returns nothing", async () => {
      routeGets([group("old", { deleted_at: "x" }), group("a/b?c#d")]);
      api.delete.mockResolvedValue(undefined);

      const result = await service.remove("p");

      expect(result).toBeUndefined();
      expect(api.delete).toHaveBeenCalledTimes(1);
      expect(api.delete).toHaveBeenCalledWith(`${GROUPS}/a%2Fb%3Fc%23d`);
    });

    it("reports no_budget naming the project with zero DELETE calls when no group is active", async () => {
      routeGets([]);

      const err = await caught(service.remove("p"));

      expect(err.kind).toBe("no_budget");
      expect(err.message).toContain("p");
      expect(err.project).toBe("p");
      expect(api.delete).not.toHaveBeenCalled();
    });

    it("makes no delete for an unknown project", async () => {
      routeGets([], new NotFoundError("Resource", "/v1/projects/ghost"));

      await expect(service.remove("ghost")).rejects.toBeInstanceOf(NotFoundError);
      expect(api.delete).not.toHaveBeenCalled();
      expect(callsTo(GROUPS)).toHaveLength(0);
    });

    it("maps an API 403 from the delete to access_denied", async () => {
      const denied = new ApiError("Access denied", 403);
      routeGets([group("live")]);
      api.delete.mockRejectedValue(denied);

      expectAccessDenied(await caught(service.remove("p")), denied);
    });

    it("remove, list with only a removed group, then read reports no_budget", async () => {
      const live = group("live");
      let items: unknown[] = [live];
      routeGets(items);
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        return { items, total: items.length };
      });
      api.delete.mockImplementation(async () => {
        items = [{ ...live, deleted_at: "2026-01-02T00:00:00Z" }];
      });

      await service.remove("p");
      const err = await caught(service.getBudget("p"));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("no_budget");
    });
  });

  describe("assign", () => {
    const input = { total_amount: 100, budget_duration: "30d" };
    const created = (extra: Record<string, unknown> = {}) =>
      group("new", {
        name: "p",
        categories: [category("new-b1", "platform"), category("new-b2", "cli")],
        ...extra,
      });
    const postsCount = () => api.post.mock.calls.length;
    const lostResponse = new ApiError("timeout of 1000ms exceeded", 500, {
      error: { message: "timeout", details: "slow", help: "retry later" },
    });

    /** Group list that is empty before the create and answers `after` once it has been attempted. */
    const listAfterCreate = (after: unknown[] | Error) => {
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        if (url === GROUPS) {
          if (api.post.mock.calls.length === 0) return { items: [], total: 0 };
          if (after instanceof Error) throw after;
          return { items: after, total: after.length };
        }
        throw new Error(`unexpected GET ${url}`);
      });
    };

    it.each([
      [{ total_amount: 0, budget_duration: "30d" }, "total must be positive"],
      [{ total_amount: Number.NaN, budget_duration: "30d" }, "must be finite"],
      [{ total_amount: 100, budget_duration: "30w" }, "duration must match"],
      [{ ...input, categories: { gpu: 10 } }, "unknown category"],
      [{ ...input, categories: { cli: 100 } }, "nothing left for platform"],
      [{ ...input, categories: { platform: 50, cli: 30 } }, "must sum to 100"],
    ])("makes zero HTTP calls for invalid input %#", async (bad, fragment) => {
      routeGets([]);

      const err = await caught(service.assign("p", bad as never));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("invalid_request");
      expect(err.message).toContain(fragment);
      expect(api.get).not.toHaveBeenCalled();
      expect(api.post).not.toHaveBeenCalled();
    });

    it("rejects an unknown project without a group read or a POST", async () => {
      routeGets([], new NotFoundError("Resource", "/v1/projects/ghost"));

      const err = await caught(service.assign("ghost", input));

      expect(err).toBeInstanceOf(NotFoundError);
      expect(callsTo(GROUPS)).toHaveLength(0);
      expect(postsCount()).toBe(0);
    });

    it("reports multiple_active_groups for two active groups and makes no POST", async () => {
      routeGets([group("a"), group("b")]);

      const err = await caught(service.assign("p", input));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("multiple_active_groups");
      expect(postsCount()).toBe(0);
    });

    it("refuses an active group with already_has_budget and makes no POST", async () => {
      routeGets([group("old", { deleted_at: "x" }), group("live")]);

      const err = await caught(service.assign("p", input));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("already_has_budget");
      expect(err.project).toBe("p");
      expect(err.message).toMatch(/increase/i);
      expect(err.message).toMatch(/decrease/i);
      expect(err.message).toMatch(/set total/i);
      expect(err.message).toMatch(/not yet available/i);
      expect(postsCount()).toBe(0);
    });

    it("creates when the only group is removed and returns outcome created", async () => {
      routeGets([group("old", { deleted_at: "x" })]);
      api.post.mockResolvedValue(created());

      const result = await service.assign("p", input);

      expect(result).toEqual({ group: created(), outcome: "created" });
      expect(postsCount()).toBe(1);
    });

    it("posts project_name, name defaulting to the project, total, duration and {pct} per category", async () => {
      routeGets([]);
      api.post.mockResolvedValue(created());

      await service.assign("p", { ...input, categories: { cli: 30, premium_models: 20 } });

      expect(api.post).toHaveBeenCalledWith(GROUPS, {
        project_name: "p",
        name: "p",
        total_amount: 100,
        budget_duration: "30d",
        categories: {
          platform: { pct: 50 },
          cli: { pct: 30 },
          premium_models: { pct: 20 },
        },
      });
    });

    it("sends 100% platform without a split and carries name and description when given", async () => {
      routeGets([]);
      api.post.mockResolvedValue(created());

      await service.assign("p", { ...input, name: "Q1", description: "d" });

      expect(api.post).toHaveBeenCalledWith(GROUPS, {
        project_name: "p",
        name: "Q1",
        total_amount: 100,
        budget_duration: "30d",
        description: "d",
        categories: { platform: { pct: 100 } },
      });
    });

    it("sends no amount fields", async () => {
      routeGets([]);
      api.post.mockResolvedValue(created());

      await service.assign("p", { ...input, categories: { cli: 30 } });

      const body = api.post.mock.calls[0][1];
      expect(JSON.stringify(body)).not.toMatch(/max_budget|soft_budget|amount_/);
      expect(Object.keys(body).sort()).toEqual(
        ["budget_duration", "categories", "name", "project_name", "total_amount"].sort(),
      );
    });

    it("encodes the project name in the detail path and the list query, not in the body", async () => {
      routeGets([]);
      api.post.mockResolvedValue(created());

      await service.assign("a/b?c#d e", input);

      expect(api.get.mock.calls[0][0]).toBe(`/v1/projects/${encodeURIComponent("a/b?c#d e")}`);
      expect(api.get).toHaveBeenCalledWith(GROUPS, { project_name: "a/b?c#d e" });
      expect(api.post.mock.calls[0][1].project_name).toBe("a/b?c#d e");
    });

    it("maps a create 409 to already_has_budget with no read afterwards", async () => {
      routeGets([]);
      const conflict = new ApiError("Conflict", 409, { error: { message: "exists" } });
      api.post.mockRejectedValue(conflict);

      const err = await caught(service.assign("p", input));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("already_has_budget");
      expect(err.cause).toBe(conflict);
      expect(err.message).toMatch(/increase/i);
      expect(err.message).toMatch(/decrease/i);
      expect(err.message).toMatch(/set total/i);
      expect(postsCount()).toBe(1);
      expect(callsTo(GROUPS)).toHaveLength(1);
    });

    it("accepts a huge total and posts it unchanged", async () => {
      routeGets([]);
      api.post.mockResolvedValue(group("new", { name: "p" }));

      await service.assign("p", { total_amount: 1e21, budget_duration: "30d" });

      expect(api.post.mock.calls[0][1]).toMatchObject({ total_amount: 1e21 });
    });

    it("on a lost response posts once, reads once, and reports created_response_lost for a match", async () => {
      api.post.mockRejectedValue(lostResponse);
      listAfterCreate([created()]);

      const result = await service.assign("p", { ...input, categories: { cli: 30 } });

      expect(result).toEqual({ group: created(), outcome: "created_response_lost" });
      expect(postsCount()).toBe(1);
      expect(callsTo(GROUPS)).toHaveLength(2);
    });

    it("matches on the category key set, not on the pct values", async () => {
      api.post.mockRejectedValue(lostResponse);
      const landed = created({ categories: [category("b1", "cli"), category("b2", "platform")] });
      listAfterCreate([landed]);

      const result = await service.assign("p", { ...input, categories: { cli: 30 } });

      expect(result.outcome).toBe("created_response_lost");
    });

    it("never retries the POST in any branch", async () => {
      const cases: Array<[unknown[] | Error, string]> = [
        [[created()], "created_response_lost"],
        [[created({ total_amount: 5 })], "different_budget_exists"],
        [[], "not_found_at_read_time"],
        [new ApiError("down", 500), "outcome_unknown"],
      ];
      for (const [after] of cases) {
        api.post.mockReset();
        api.post.mockRejectedValue(lostResponse);
        listAfterCreate(after);
        await service.assign("p", input).catch(() => undefined);
        expect(postsCount()).toBe(1);
      }
      api.post.mockReset();
      api.post.mockRejectedValue(new ApiError("Conflict", 409));
      routeGets([]);
      await service.assign("p", input).catch(() => undefined);
      expect(postsCount()).toBe(1);
    });

    it.each([
      ["total", { total_amount: 200 }],
      ["duration", { budget_duration: "8h" }],
      ["name", { name: "other" }],
      [
        "category set",
        { categories: [category("b1", "platform"), category("b2", "premium_models")] },
      ],
    ])("reports different_budget_exists when the active group differs in %s", async (_n, diff) => {
      api.post.mockRejectedValue(lostResponse);
      const other = created(diff);
      listAfterCreate([other]);

      const result = await service.assign("p", { ...input, categories: { cli: 30 } });

      expect(result).toEqual({ group: other, outcome: "different_budget_exists" });
      expect(postsCount()).toBe(1);
    });

    it("throws not_found_at_read_time with the create error as cause when no active group is listed", async () => {
      api.post.mockRejectedValue(lostResponse);
      listAfterCreate([created({ deleted_at: "x" })]);

      const err = await caught(service.assign("p", input));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("not_found_at_read_time");
      expect(err.message).toContain("not found at read time, may still land");
      expect(err.message).toContain("p");
      expect(err.project).toBe("p");
      expect(err.cause).toBe(lostResponse);
      expect(postsCount()).toBe(1);
    });

    it("throws outcome_unknown carrying both errors when the list read fails too", async () => {
      api.post.mockRejectedValue(lostResponse);
      const readFailure = new ApiError("Bad gateway", 502);
      listAfterCreate(readFailure);

      const err = await caught(service.assign("p", input));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("outcome_unknown");
      expect(err.message).toContain("outcome unknown");
      expect(err.cause).toBe(lostResponse);
      expect(err.causes).toEqual([lostResponse, readFailure]);
      expect(postsCount()).toBe(1);
    });

    it("keeps status, message, details and help of a non-409 create error in the cause", async () => {
      api.post.mockRejectedValue(lostResponse);
      listAfterCreate([]);

      const err = await caught(service.assign("p", input));

      expect(err.cause).toBe(lostResponse);
      expect(err.cause.statusCode).toBe(500);
      expect(err.cause.message).toBe("timeout of 1000ms exceeded");
      expect(err.cause.response.error.details).toBe("slow");
      expect(err.cause.response.error.help).toBe("retry later");
    });

    it("surfaces multiple_active_groups from the read with the create error as cause", async () => {
      api.post.mockRejectedValue(lostResponse);
      listAfterCreate([created(), group("b", { name: "p" })]);

      const err = await caught(service.assign("p", input));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("multiple_active_groups");
      expect(err.cause).toBe(lostResponse);
    });

    it.each([400, 401, 403, 404, 422])(
      "throws a create refused with %i unchanged, with no read after it",
      async (status) => {
        const refusal =
          status === 404
            ? new NotFoundError("Resource", "/v1/admin/project-budget-groups")
            : new ApiError("refused", status, { error: { message: "refused", help: "h" } });
        api.post.mockRejectedValue(refusal);
        listAfterCreate([created()]);

        const err = await caught(service.assign("p", input));

        if (status === 403) {
          expectAccessDenied(err, refusal);
        } else {
          expect(err).toBe(refusal);
        }
        expect(postsCount()).toBe(1);
        expect(callsTo(GROUPS)).toHaveLength(1);
      },
    );

    it("classifies a listed active group without categories instead of crashing", async () => {
      api.post.mockRejectedValue(lostResponse);
      const { categories: _omitted, ...bare } = created();
      listAfterCreate([bare]);

      const result = await service.assign("p", input);

      expect(result.outcome).toBe("different_budget_exists");
      expect(result.group.categories).toEqual([]);
      expect(postsCount()).toBe(1);
    });

    it("still reads once after a create answered with 5xx", async () => {
      api.post.mockRejectedValue(new ApiError("Bad gateway", 502));
      listAfterCreate([created({ categories: [category("new-b1", "platform")] })]);

      const result = await service.assign("p", input);

      expect(result.outcome).toBe("created_response_lost");
      expect(postsCount()).toBe(1);
      expect(callsTo(GROUPS)).toHaveLength(2);
    });

    it("assign, remove, assign again, read", async () => {
      let items: unknown[] = [];
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        return { items, total: items.length };
      });
      api.post.mockImplementation(async () => {
        const g = created({ group_id: `g${items.length}` });
        items = [...items, g];
        return g;
      });
      api.delete.mockImplementation(async () => {
        items = items.map((g) => ({ ...(g as object), deleted_at: "x" }));
      });

      await service.assign("p", input);
      await service.remove("p");
      const second = await service.assign("p", input);
      const read = await service.getBudget("p");

      expect(second.outcome).toBe("created");
      expect(read.group_id).toBe("g1");
    });
  });

  describe.each(["reset", "rebalance"] as const)("%s", (action) => {
    const answered = group("live", {
      categories: [category("live-b1", "platform"), category("live-b2", "cli")],
    });
    const failedRow = { ...member("u2", "live-b2"), sync_status: "FAILED" };
    const membersUrl = (id: string) => `/v1/admin/project-budgets/${id}/members`;

    /** Detail and list answer; members answered per budget id (value or Error). */
    const routeAll = (
      items: unknown[],
      members: Record<string, { data: unknown[] } | Error> = {},
    ) => {
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        if (url === GROUPS) return { items, total: items.length };
        const hit = Object.entries(members).find(([id]) => url === membersUrl(id));
        if (!hit) throw new Error(`unexpected GET ${url}`);
        if (hit[1] instanceof Error) throw hit[1];
        return hit[1];
      });
    };
    const memberCalls = () => callsTo("/v1/admin/project-budgets/").map((c: unknown[]) => c[0]);

    it("posts to the encoded active group id without a body and returns group and members", async () => {
      api.post.mockResolvedValue(answered);
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        if (url === GROUPS)
          return { items: [group("old", { deleted_at: "x" }), group("a/b?c#d")], total: 2 };
        if (url === membersUrl("live-b1")) return { data: [member("u1", "live-b1")] };
        if (url === membersUrl("live-b2")) return { data: [member("u3", "live-b2")] };
        throw new Error(`unexpected GET ${url}`);
      });

      const result = await service[action]("p");

      expect(api.post).toHaveBeenCalledTimes(1);
      expect(api.post.mock.calls[0]).toEqual([`${GROUPS}/a%2Fb%3Fc%23d/${action}`]);
      expect(result).toEqual({
        group: answered,
        members: [member("u1", "live-b1"), member("u3", "live-b2")],
        failed_members: [],
      });
      expect("members_error" in result).toBe(false);
      expect(memberCalls()).toEqual([membersUrl("live-b1"), membersUrl("live-b2")]);
    });

    it("lists FAILED members in failed_members without throwing", async () => {
      routeAll([group("live")], {
        "live-b1": { data: [member("u1", "live-b1")] },
        "live-b2": { data: [failedRow] },
      });
      api.post.mockResolvedValue(answered);

      const result = await service[action]("p");

      expect(result.members).toEqual([member("u1", "live-b1"), failedRow]);
      expect(result.failed_members).toEqual([failedRow]);
      expect(result.members_error).toBeUndefined();
    });

    it("reads members of the categories the action answered with, not of the earlier list", async () => {
      routeAll([group("live")], { "new-b9": { data: [member("u9", "new-b9")] } });
      const other = group("live", { categories: [category("new-b9", "platform")] });
      api.post.mockResolvedValue(other);

      const result = await service[action]("p");

      expect(memberCalls()).toEqual([membersUrl("new-b9")]);
      expect(result.members).toEqual([member("u9", "new-b9")]);
    });

    it(`${action} applied but member read rejects: resolves with the group and members_error`, async () => {
      const readError = new ApiError("Access denied", 403, {
        error: { message: "Access denied", details: "d", help: "h" },
      });
      routeAll([group("live")], {
        "live-b1": { data: [member("u1", "live-b1")] },
        "live-b2": readError,
      });
      api.post.mockResolvedValue(answered);

      const result = await service[action]("p");

      expect(result.group).toEqual(answered);
      expect(result.members_error).toBe(readError);
      expect(result.members).toEqual([]);
      expect(result.failed_members).toEqual([]);
      expect(api.post).toHaveBeenCalledTimes(1);
    });

    it("stops reading members at the first failing read", async () => {
      routeAll([group("live")], { "live-b1": new ApiError("boom", 500) });
      api.post.mockResolvedValue(answered);

      const result = await service[action]("p");

      expect(result.members_error).toBeInstanceOf(ApiError);
      expect(memberCalls()).toEqual([membersUrl("live-b1")]);
    });

    it("returns empty members for an answered group without categories", async () => {
      routeAll([group("live")]);
      api.post.mockResolvedValue(group("live", { categories: [] }));

      const result = await service[action]("p");

      expect(result.members).toEqual([]);
      expect(result.failed_members).toEqual([]);
      expect(result.members_error).toBeUndefined();
    });

    it("reports no_budget and makes no POST when the project has no active group", async () => {
      routeAll([group("old", { deleted_at: "x" })]);

      const err = await caught(service[action]("p"));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("no_budget");
      expect(api.post).not.toHaveBeenCalled();
    });

    it("makes no group call and no POST for an unknown project", async () => {
      routeGets([], new NotFoundError("Resource", "/v1/projects/ghost"));

      await expect(service[action]("ghost")).rejects.toBeInstanceOf(NotFoundError);
      expect(api.post).not.toHaveBeenCalled();
      expect(callsTo(GROUPS)).toHaveLength(0);
    });

    it.each([[undefined], [{}], [{ unexpected: true }]])(
      "reports outcome_unknown with the cause when the POST answer cannot be read (%j)",
      async (body) => {
        routeAll([group("live")]);
        api.post.mockResolvedValue(body);

        const err = await caught(service[action]("p"));

        expect(err).toBeInstanceOf(ProjectBudgetError);
        expect(err.kind).toBe("outcome_unknown");
        expect(err.project).toBe("p");
        expect(err.message).toContain("may have been applied");
        expect(err.cause).toBeDefined();
        expect(api.post).toHaveBeenCalledTimes(1);
        expect(memberCalls()).toEqual([]);
      },
    );

    it("maps a POST 403 to access_denied, with no retry and no member read", async () => {
      const denied = new ApiError("Access denied", 403, { error: { message: "Access denied" } });
      routeAll([group("live")]);
      api.post.mockRejectedValue(denied);

      const err = await caught(service[action]("p"));

      expectAccessDenied(err, denied);
      expect(api.post).toHaveBeenCalledTimes(1);
      expect(memberCalls()).toEqual([]);
    });
  });

  describe("response validation", () => {
    it("rejects a group list item of an unexpected shape at the boundary", async () => {
      routeGets([{ group_id: "g", categories: "none" }]);

      await expect(service.getBudget("p")).rejects.toThrow();
    });

    it("rejects a members response without data", async () => {
      routeGets([group("live")]);
      api.get.mockImplementationOnce(async () => ({ name: "p", members: [] }));
      api.get.mockImplementationOnce(async () => ({ items: [group("live")], total: 1 }));
      api.get.mockImplementationOnce(async () => ({ rows: [] }));

      await expect(service.getMembers("p")).rejects.toThrow();
    });

    it("keeps fields the SDK does not model", async () => {
      routeGets([group("live", { future_field: 7 })]);

      expect(await service.getBudget("p")).toMatchObject({ future_field: 7 });
    });

    it("treats an unparseable create answer as a lost response and reads once", async () => {
      api.post.mockResolvedValue({ unexpected: true });
      const input = { total_amount: 100, budget_duration: "30d" };
      const matching = group("new", { name: "p", categories: [category("new-b1", "platform")] });
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        const items = api.post.mock.calls.length === 0 ? [] : [matching];
        return { items, total: items.length };
      });

      const result = await service.assign("p", input);

      expect(result.outcome).toBe("created_response_lost");
      expect(api.post).toHaveBeenCalledTimes(1);
    });
  });

  describe("blank project name", () => {
    const methods = ["getBudget", "getMembers", "remove", "reset", "rebalance"] as const;

    it.each(
      methods.flatMap((method) => ["", "   ", undefined].map((name) => [method, name] as const)),
    )("%s(%p) is invalid_request with zero HTTP calls", async (method, name) => {
      const err = await caught(service[method](name as never));

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("invalid_request");
      expect(err.message).toContain("project name must be a non-empty string");
      expect(api.get).not.toHaveBeenCalled();
      expect(api.post).not.toHaveBeenCalled();
      expect(api.delete).not.toHaveBeenCalled();
    });

    it.each(["", "   ", undefined])(
      "assign(%p) is invalid_request with zero HTTP calls",
      async (name) => {
        const err = await caught(
          service.assign(name as never, { total_amount: 100, budget_duration: "30d" }),
        );

        expect(err).toBeInstanceOf(ProjectBudgetError);
        expect(err.kind).toBe("invalid_request");
        expect(api.get).not.toHaveBeenCalled();
        expect(api.post).not.toHaveBeenCalled();
      },
    );
  });

  describe("encoding", () => {
    it.each(["a/b", "a?b", "a#b", "a b", "a/b?c#d e"])(
      "encodes the project name %p in the detail path and the query value",
      async (name) => {
        routeGets([group("live")]);

        await service.getBudget(name);

        expect(api.get.mock.calls[0][0]).toBe(`/v1/projects/${encodeURIComponent(name)}`);
        expect(api.get.mock.calls[0][0]).not.toMatch(/[?#]/);
        expect(api.get).toHaveBeenCalledWith(GROUPS, { project_name: name });
      },
    );
  });

  describe("budgets outside any group", () => {
    const PROJECTS = "/v1/projects";
    const listPage = (rows: unknown[]) => ({
      data: rows,
      pagination: { total: rows.length, page: 0, per_page: 100 },
    });
    const row = (name: string, budgets: unknown) => ({
      name,
      project_type: "standard",
      user_count: 1,
      admin_count: 1,
      budgets,
    });
    const budget = (budget_category: string) => ({
      budget_id: `b-${budget_category}`,
      name: `p/${budget_category}`,
      budget_category,
      soft_budget: 8,
      max_budget: 10,
      budget_duration: "30d",
      member_count: 1,
      allocated_member_budget_total: 5,
    });
    const routeWithList = (
      items: unknown[],
      list: unknown,
      detail: Record<string, unknown> = { name: "p", display_name: null, members: [] },
    ) => {
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return detail;
        if (url === GROUPS) return { items, total: items.length };
        if (url === PROJECTS) {
          if (list instanceof Error) throw list;
          return list;
        }
        throw new Error(`unexpected GET ${url}`);
      });
    };
    const listReads = () => api.get.mock.calls.filter((c: unknown[]) => c[0] === PROJECTS);
    const input = { total_amount: 100, budget_duration: "30d" };
    const methods: Record<string, (s: ProjectBudgetGroupService) => Promise<unknown>> = {
      getBudget: (s) => s.getBudget("p"),
      getMembers: (s) => s.getMembers("p"),
      remove: (s) => s.remove("p"),
      reset: (s) => s.reset("p"),
      rebalance: (s) => s.rebalance("p"),
    };

    it.each(Object.keys(methods))(
      "%s reports ungrouped budgets with one list read and no write",
      async (method) => {
        routeWithList([], listPage([row("p", [budget("cli")])]));

        const err = await caught(methods[method](service));

        expect(err.kind).toBe("no_budget");
        expect(err.message).toBe("project has budgets outside any budget group: p");
        expect(err.project).toBe("p");
        expect(err.has_ungrouped_budgets).toBe(true);
        expect(listReads()).toHaveLength(1);
        expect(listReads()[0][1]).toMatchObject({ search: "p", per_page: 100, page: 0 });
        expect(api.delete).not.toHaveBeenCalled();
        expect(api.post).not.toHaveBeenCalled();
      },
    );

    it("keeps the plain message and a false flag when the project has no budgets", async () => {
      routeWithList([], listPage([row("p", [])]));

      const err = await caught(service.getBudget("p"));

      expect(err.message).toBe("project has no budget: p");
      expect(err.has_ungrouped_budgets).toBe(false);
    });

    it.each([
      ["a display name", { name: "p", display_name: "Project P", members: [] }],
      ["no display name", { name: "p", display_name: null, members: [] }],
    ])("searches the technical name for a project with %s", async (_label, detail) => {
      routeWithList([], listPage([row("p", [])]), detail);

      await caught(service.getBudget("p"));

      expect(listReads()).toHaveLength(1);
      expect(listReads()[0][1]).toMatchObject({ search: "p" });
    });

    it("matches the project by exact name, not by another row of the page", async () => {
      routeWithList([], listPage([row("p-other", [budget("cli")]), row("p", [])]));

      const err = await caught(service.getBudget("p"));

      expect(err.has_ungrouped_budgets).toBe(false);
    });

    it("leaves the flag unset when the project is not on the page", async () => {
      routeWithList([], listPage([row("other", [budget("cli")])]));

      const err = await caught(service.getBudget("p"));

      expect(err.message).toBe("project has no budget: p");
      expect(err.has_ungrouped_budgets).toBeUndefined();
    });

    it("leaves the flag unset when the platform omits budgets", async () => {
      routeWithList([], listPage([row("p", undefined)]));

      const err = await caught(service.getBudget("p"));

      expect(err.message).toBe("project has no budget: p");
      expect(err.has_ungrouped_budgets).toBeUndefined();
    });

    it.each([
      ["a rejected read", new ApiError("server error", 500)],
      ["a malformed body", { items: [] }],
      ["a connection error", new Error("connect ECONNREFUSED 127.0.0.1:443")],
      ["a timeout", new Error("timeout of 1000ms exceeded")],
    ])(
      "keeps the original no_budget on %s, drops the secondary failure and sets no flag",
      async (_label, answer) => {
        routeWithList([], answer);

        const err = await caught(service.remove("p"));

        expect(err.kind).toBe("no_budget");
        expect(err.message).toBe("project has no budget: p");
        expect(err.has_ungrouped_budgets).toBeUndefined();
        expect(err.cause).toBeUndefined();
        expect(api.delete).not.toHaveBeenCalled();
      },
    );

    it("reads nothing extra when an active group exists", async () => {
      routeWithList([group("live")], listPage([row("p", [budget("cli")])]));

      const result = await service.getBudget("p");

      expect(result.group_id).toBe("live");
      expect(listReads()).toHaveLength(0);
    });

    it.each(Object.keys(methods))(
      "%s keeps the plain message and a false flag when the project has no budgets",
      async (method) => {
        routeWithList([], listPage([row("p", [])]));

        const err = await caught(methods[method](service));

        expect(err.kind).toBe("no_budget");
        expect(err.message).toBe("project has no budget: p");
        expect(err.has_ungrouped_budgets).toBe(false);
        expect(listReads()).toHaveLength(1);
        expect(api.delete).not.toHaveBeenCalled();
        expect(api.post).not.toHaveBeenCalled();
      },
    );

    const unsetAnswers: Array<[string, unknown]> = [
      ["the project not on the page", listPage([row("other", [budget("cli")])])],
      ["budgets absent from the row", listPage([row("p", undefined)])],
      ["a rejected read", new ApiError("server error", 500)],
      ["a malformed body", { items: [] }],
      ["a connection error", new Error("connect ECONNREFUSED 127.0.0.1:443")],
      ["a timeout", new Error("timeout of 1000ms exceeded")],
    ];
    it.each(
      Object.keys(methods).flatMap((method) =>
        unsetAnswers.map(([label, answer]) => [method, label, answer]),
      ) as Array<[string, string, unknown]>,
    )(
      "%s leaves the flag unset on %s, keeps the plain no_budget and makes no write",
      async (method, _label, answer) => {
        routeWithList([], answer);

        const err = await caught(methods[method](service));

        expect(err.kind).toBe("no_budget");
        expect(err.message).toBe("project has no budget: p");
        expect(err.has_ungrouped_budgets).toBeUndefined();
        expect(err.cause).toBeUndefined();
        expect(api.delete).not.toHaveBeenCalled();
        expect(api.post).not.toHaveBeenCalled();
      },
    );

    it("mocked remove then assign again is not blocked by ungrouped budgets", async () => {
      let items: unknown[] = [];
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", display_name: null, members: [] };
        if (url === GROUPS) return { items, total: items.length };
        if (url === PROJECTS) {
          const live = (items as Array<{ deleted_at?: string; categories: { category: string }[] }>)
            .filter((g) => !g.deleted_at);
          return listPage([row("p", live.flatMap((g) => g.categories.map((c) => budget(c.category))))]);
        }
        throw new Error(`unexpected GET ${url}`);
      });
      api.post.mockImplementation(async () => {
        const created = group(`g${items.length}`, { name: "p" });
        items = [...items, created];
        return created;
      });
      api.delete.mockImplementation(async () => {
        items = items.map((g) => ({ ...(g as object), deleted_at: "2026-12-14T00:00:00Z" }));
      });
      const input = { total_amount: 100, budget_duration: "30d", categories: { cli: 30 } };

      const first = await service.assign("p", input);
      await service.remove("p");
      const err = await caught(service.getBudget("p"));
      const second = await service.assign("p", input);

      expect(first.outcome).toBe("created");
      expect(err.kind).toBe("no_budget");
      expect(err.has_ungrouped_budgets).toBe(false);
      expect(second.outcome).toBe("created");
      expect(api.post).toHaveBeenCalledTimes(2);
      expect(api.delete).toHaveBeenCalledTimes(1);
      expect(listReads()).toHaveLength(3);
    });
  });

  describe("assign with ungrouped budgets", () => {
    const PROJECTS = "/v1/projects";
    const input = { total_amount: 100, budget_duration: "30d" };
    const row = (name: string, budgets: unknown) => ({
      name,
      project_type: "standard",
      user_count: 1,
      admin_count: 1,
      budgets,
    });
    const budget = (budget_category: string) => ({
      budget_id: `b-${budget_category}`,
      name: `p/${budget_category}`,
      budget_category,
      soft_budget: 8,
      max_budget: 10,
      budget_duration: "30d",
      member_count: 1,
      allocated_member_budget_total: 5,
    });
    const routeAssign = (items: unknown[], list: unknown) => {
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", display_name: null, members: [] };
        if (url === GROUPS) return { items, total: items.length };
        if (url === PROJECTS) {
          if (list instanceof Error) throw list;
          return list;
        }
        throw new Error(`unexpected GET ${url}`);
      });
    };
    const listReads = () => api.get.mock.calls.filter((c: unknown[]) => c[0] === PROJECTS);
    const page = (rows: unknown[]) => ({
      data: rows,
      pagination: { total: rows.length, page: 0, per_page: 100 },
    });

    it("refuses before the POST when a listed ungrouped budget has a requested category", async () => {
      routeAssign([], page([row("p", [budget("cli")])]));

      const err = await caught(service.assign("p", { ...input, categories: { cli: 30 } }));

      expect(err.kind).toBe("already_has_budget");
      expect(err.message).toBe("project has budgets outside any budget group: p");
      expect(err.has_ungrouped_budgets).toBe(true);
      expect(api.post).not.toHaveBeenCalled();
      expect(listReads()).toHaveLength(1);
    });

    it("treats the default platform split as a requested category", async () => {
      routeAssign([], page([row("p", [budget("platform")])]));

      const err = await caught(service.assign("p", input));

      expect(err.has_ungrouped_budgets).toBe(true);
      expect(api.post).not.toHaveBeenCalled();
    });

    it("posts when the ungrouped budgets are in other categories", async () => {
      routeAssign([], page([row("p", [budget("cli")])]));
      api.post.mockResolvedValue(group("new", { name: "p" }));

      const result = await service.assign("p", { ...input, categories: { premium_models: 20 } });

      expect(result.outcome).toBe("created");
      expect(api.post).toHaveBeenCalledTimes(1);
      expect(listReads()).toHaveLength(1);
    });

    it.each([
      ["the list read fails", new ApiError("server error", 500)],
      ["the list body is malformed", { items: [] }],
    ])("posts when %s", async (_label, answer) => {
      routeAssign([], answer);
      api.post.mockResolvedValue(group("new", { name: "p" }));

      const result = await service.assign("p", { ...input, categories: { cli: 30 } });

      expect(result.outcome).toBe("created");
      expect(api.post).toHaveBeenCalledTimes(1);
    });

    it("refuses an active group with the plain already_has_budget and reads no list", async () => {
      routeAssign([group("live")], page([row("p", [budget("cli")])]));

      const err = await caught(service.assign("p", { ...input, categories: { cli: 30 } }));

      expect(err.kind).toBe("already_has_budget");
      expect(err.message).toContain("already has a budget");
      expect(err.has_ungrouped_budgets).toBeUndefined();
      expect(listReads()).toHaveLength(0);
      expect(api.post).not.toHaveBeenCalled();
    });
  });

  describe("platform answers on every typed method", () => {
    const BUDGET_OFF = {
      error: {
        message: "Feature not available",
        details: "Budget management is not enabled for this customer.",
        help: null,
      },
    };
    const invoke: Record<string, (s: ProjectBudgetGroupService) => Promise<unknown>> = {
      getBudget: (s) => s.getBudget("p"),
      getMembers: (s) => s.getMembers("p"),
      remove: (s) => s.remove("p"),
      reset: (s) => s.reset("p"),
      rebalance: (s) => s.rebalance("p"),
      assign: (s) => s.assign("p", { total_amount: 100, budget_duration: "30d" }),
    };

    it.each(Object.keys(invoke))(
      "%s maps a budget-off 403 from the project read to unavailable, with no group call",
      async (method) => {
        const denied = new ApiError("Feature not available", 403, BUDGET_OFF);
        routeGets([], denied);

        const err = await caught(invoke[method](service));

        expect(err).toBeInstanceOf(ProjectBudgetError);
        expect(err.kind).toBe("unavailable");
        expect(err.status).toBe(403);
        expect(err.reason).toBe(
          "Feature not available: Budget management is not enabled for this customer.",
        );
        expect(err.message).toBe(err.reason);
        expect(err.cause).toBe(denied);
        expect(callsTo(GROUPS)).toHaveLength(0);
      },
    );

    it.each(["getBudget", "getMembers", "remove", "reset", "rebalance", "assign"])(
      "%s maps a budget-off 403 from the group list to unavailable",
      async (method) => {
        const denied = new ApiError("Feature not available", 403, BUDGET_OFF);
        api.get.mockImplementation(async (url: string) => {
          if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
          throw denied;
        });

        const err = await caught(invoke[method](service));

        expect(err.kind).toBe("unavailable");
        expect(err.cause).toBe(denied);
      },
    );

    it.each([401, 500])("%i from a read is not remapped on getBudget", async (status) => {
      const failure = new ApiError("failed", status, { error: { message: "failed" } });
      routeGets([], failure);

      expect(await caught(service.getBudget("p"))).toBe(failure);
    });

    it("a 404 from a group read is not remapped to a budget error", async () => {
      const missing = new NotFoundError("Resource", "/v1/admin/project-budget-groups");
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        throw missing;
      });

      const err = await caught(service.getBudget("p"));

      expect(err).toBe(missing);
      expect(err).toBeInstanceOf(NotFoundError);
    });

    it("a 409 from the create is not remapped and keeps already_has_budget", async () => {
      const conflict = new ApiError("Conflict", 409, { error: { message: "exists" } });
      api.post.mockRejectedValue(conflict);
      routeGets([]);

      const err = await caught(service.assign("p", { total_amount: 100, budget_duration: "30d" }));

      expect(err.kind).toBe("already_has_budget");
      expect(err.cause).toBe(conflict);
    });

    it("a non-API failure is not turned into a budget error", async () => {
      const zodFailure = new Error("unexpected shape");
      api.get.mockRejectedValue(zodFailure);

      expect(await caught(service.getBudget("p"))).toBe(zodFailure);
    });
  });

  describe("assign with amounts", () => {
    const noCalls = () => {
      expect(api.get).not.toHaveBeenCalled();
      expect(api.post).not.toHaveBeenCalled();
    };

    it("posts the sum as total and the percentages, with no amount fields", async () => {
      routeGets([]);
      api.post.mockResolvedValue(group("new", { name: "p" }));

      const result = await service.assign("p", {
        budget_duration: "30d",
        category_amounts: { platform: 1400, cli: 600 },
      });

      expect(result.outcome).toBe("created");
      expect(api.post).toHaveBeenCalledTimes(1);
      const body = api.post.mock.calls[0][1];
      expect(body).toEqual({
        project_name: "p",
        name: "p",
        total_amount: 2000,
        budget_duration: "30d",
        categories: { platform: { pct: 70 }, cli: { pct: 30 } },
      });
      expect(body).not.toHaveProperty("category_amounts");
    });

    it("keeps a given total that matches the sum", async () => {
      routeGets([]);
      api.post.mockResolvedValue(group("new", { name: "p" }));

      await service.assign("p", {
        total_amount: 2000,
        budget_duration: "30d",
        category_amounts: { platform: 1400, cli: 600 },
      });

      expect(api.post.mock.calls[0][1]).toMatchObject({ total_amount: 2000 });
    });

    it("rejects a given total that differs from the sum before any HTTP call", async () => {
      const err = await caught(
        service.assign("p", {
          total_amount: 1500,
          budget_duration: "30d",
          category_amounts: { platform: 1000, cli: 600 },
        }),
      );

      expect(err.kind).toBe("invalid_request");
      expect(err.message).toContain("does not match the sum");
      noCalls();
    });

    it.each([
      ["platform left out", { cli: 500 }, "nothing left for platform"],
      ["a zero amount", { platform: 100, cli: 0 }, "must be positive"],
      ["a negative amount", { platform: 100, cli: -5 }, "must be positive"],
      ["a NaN amount", { platform: Number.NaN, cli: 10 }, "must be finite"],
      ["an infinite amount", { platform: Number.POSITIVE_INFINITY }, "must be finite"],
      ["an unknown category", { platform: 100, gpu: 10 }, "unknown category"],
    ])("rejects %s before any HTTP call", async (_label, amounts, message) => {
      const err = await caught(
        service.assign("p", { budget_duration: "30d", category_amounts: amounts }),
      );

      expect(err.kind).toBe("invalid_request");
      expect(err.message).toContain(message);
      noCalls();
    });

    it("rejects amounts together with percentages before any HTTP call", async () => {
      const err = await caught(
        service.assign("p", {
          budget_duration: "30d",
          categories: { cli: 30 },
          category_amounts: { platform: 1400, cli: 600 },
        }),
      );

      expect(err.message).toContain("mutually exclusive");
      noCalls();
    });

    it("needs a total when no amounts are given", async () => {
      const err = await caught(
        service.assign("p", { budget_duration: "30d" } as unknown as ProjectBudgetAssignInput),
      );

      expect(err.kind).toBe("invalid_request");
      noCalls();
    });
  });

  describe("client wiring", () => {
    const clientConfig = {
      auth_server_url: "https://auth.example.com",
      auth_realm_name: "test-realm",
      codemie_api_domain: "https://api.example.com",
      auth_client_id: "test-client",
      auth_client_secret: "test-secret",
      username: "test-user",
      password: "test-password",
    };

    it("exposes projectBudgetGroups and rebuilds it on refresh", async () => {
      const creds = { getToken: jest.fn<() => Promise<string>>(), clearCache: jest.fn() };
      creds.getToken.mockResolvedValue("token");
      (KeycloakCredentials as unknown as jest.Mock).mockImplementation(() => creds);
      const client = new CodeMieClient(clientConfig);
      const before = client.projectBudgetGroups;
      expect(before).toBeInstanceOf(ProjectBudgetGroupService);

      await client.refreshToken();

      expect(client.projectBudgetGroups).toBeInstanceOf(ProjectBudgetGroupService);
      expect(client.projectBudgetGroups).not.toBe(before);
    });
  });
});
