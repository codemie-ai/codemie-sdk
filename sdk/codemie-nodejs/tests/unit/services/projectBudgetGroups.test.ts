import { beforeEach, describe, expect, it, jest } from "@jest/globals";
import { KeycloakCredentials } from "../../../src/auth/credentials";
import { CodeMieClient } from "../../../src/client/client";
import { ApiError, NotFoundError } from "../../../src/exceptions";
import { ProjectBudgetError } from "../../../src/models/projectBudget";
import { ProjectBudgetGroupService } from "../../../src/services/projectBudgetGroups";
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

    it("propagates an API 403 from the list unchanged", async () => {
      const denied = new ApiError("Access denied", 403, { error: { message: "Access denied" } });
      api.get.mockImplementation(async (url: string) => {
        if (url.startsWith("/v1/projects/")) return { name: "p", members: [] };
        throw denied;
      });

      const err = await caught(service.getBudget("p"));

      expect(err).toBe(denied);
    });

    it("propagates a non-404 project detail error unchanged", async () => {
      const denied = new ApiError("Feature not available", 403);
      routeGets([], denied);

      const err = await caught(service.getBudget("p"));

      expect(err).toBe(denied);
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

    it("makes no delete for an unknown project", async () => {
      routeGets([], new NotFoundError("Resource", "/v1/projects/ghost"));

      await expect(service.remove("ghost")).rejects.toBeInstanceOf(NotFoundError);
      expect(api.delete).not.toHaveBeenCalled();
      expect(callsTo(GROUPS)).toHaveLength(0);
    });

    it("propagates an API 403 from the delete unchanged", async () => {
      const denied = new ApiError("Access denied", 403);
      routeGets([group("live")]);
      api.delete.mockRejectedValue(denied);

      await expect(service.remove("p")).rejects.toBe(denied);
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
