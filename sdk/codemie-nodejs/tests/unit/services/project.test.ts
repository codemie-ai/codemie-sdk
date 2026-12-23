import { jest, describe, expect, it, beforeEach } from "@jest/globals";
import { ZodError } from "zod";
import { ProjectService } from "../../../src/services/project";
import { ApiRequestHandler } from "../../../src/utils/http";
import { ApiError, NotFoundError } from "../../../src/exceptions";
import { ProjectBudgetError } from "../../../src/models/projectBudget";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

describe("ProjectService", () => {
  const config = { apiDomain: "https://api.example.com", token: "t" };
  let service: ProjectService;
  let api: any;

  const users = (n: number) =>
    Array.from({ length: n }, (_, i) => ({ user_id: `u${i}`, is_project_admin: false }));
  const ids = (n: number) =>
    Array.from(
      { length: n },
      (_, i) => `${String(i).padStart(8, "0")}-aaaa-bbbb-cccc-dddddddddddd`,
    );

  beforeEach(() => {
    api = {
      get: jest.fn(),
      post: jest.fn(),
      put: jest.fn(),
      patch: jest.fn(),
      delete: jest.fn(),
      postMultipart: jest.fn(),
    };
    (ApiRequestHandler as unknown as jest.Mock).mockImplementation(() => api);
    service = new ProjectService(config);
  });

  it("createProject posts the request and unwraps data", async () => {
    api.post.mockResolvedValue({ data: { name: "p" } });
    const req = { name: "p", cli_analytics_enabled: true };

    const result = await service.createProject(req);

    expect(api.post).toHaveBeenCalledWith("/v1/projects", req);
    expect(result).toEqual({ name: "p" });
  });

  it("falls back to the body when data is absent", async () => {
    api.get.mockResolvedValue({ name: "p", members: [] });

    const result = await service.getProjectDetail("p");

    expect(result).toEqual({ name: "p", members: [] });
  });

  it("getProjectDetail gets the encoded url and unwraps data", async () => {
    api.get.mockResolvedValue({ data: { name: "a b", members: [] } });

    const result = await service.getProjectDetail("a b");

    expect(api.get).toHaveBeenCalledWith("/v1/projects/a%20b");
    expect(result).toEqual({ name: "a b", members: [] });
  });

  describe("getProjectDetail include_spending", () => {
    it("sends no query options by default", async () => {
      api.get.mockResolvedValue({ name: "p", members: [] });
      await service.getProjectDetail("p");
      expect(api.get).toHaveBeenCalledWith("/v1/projects/p");
    });

    it("sends include_spending as True when asked", async () => {
      api.get.mockResolvedValue({ name: "p", members: [] });
      await service.getProjectDetail("p", { include_spending: true });
      expect(api.get).toHaveBeenCalledWith("/v1/projects/p", { include_spending: "True" });
    });

    it("omits include_spending when false", async () => {
      api.get.mockResolvedValue({ name: "p", members: [] });
      await service.getProjectDetail("p", { include_spending: false });
      expect(api.get).toHaveBeenCalledWith("/v1/projects/p");
    });

    it("returns spending and widget sections and leaves absent ones undefined", async () => {
      api.get.mockResolvedValueOnce({
        name: "p",
        members: [],
        spending: {
          current_spending: 2,
          budget_reset_at: "2026-01-01T00:00:00Z",
          time_until_reset: "3d",
          budget_limit: 10,
          total: 10,
          spend_unavailable: false,
          spend_partial: false,
          spend_missing_amount: null,
        },
        spending_widget: {
          data: {
            columns: [{ id: "c", label: "C", type: "number", description: "" }],
            rows: [
              {
                budget_id: "b1",
                budget_category: "cli",
                is_assigned: true,
                current_spending: 2,
                budget_limit: 10,
                total: 10,
                spend_unavailable: false,
                spend_partial: false,
                spend_missing_amount: null,
              },
            ],
          },
        },
      });
      const full = await service.getProjectDetail("p", { include_spending: true });
      expect(full.spending?.budget_limit).toBe(10);
      expect(full.spending_widget?.data.rows[0].budget_id).toBe("b1");

      api.get.mockResolvedValueOnce({ name: "p", members: [] });
      const bare = await service.getProjectDetail("p");
      expect(bare.spending).toBeUndefined();
      expect(bare.spending_widget).toBeUndefined();
    });
  });

  describe("empty ids", () => {
    it("rejects an empty projectName without a request", async () => {
      await expect(service.getProjectDetail("")).rejects.toThrow("must not be empty");
      expect(api.get).not.toHaveBeenCalled();
    });
  });

  describe("allowed models", () => {
    it("updateAllowedModels PATCHes only the defined fields and unwraps data", async () => {
      api.patch.mockResolvedValue({ data: { name: "p", allowed_models: ["m1"] } });

      const result = await service.updateAllowedModels("a/b", {
        allowed_models: ["m1"],
        default_model: undefined,
      });

      expect(api.patch).toHaveBeenCalledWith("/v1/projects/a%2Fb/allowed-models", {
        allowed_models: ["m1"],
      });
      expect(result).toEqual({ name: "p", allowed_models: ["m1"] });
    });

    it("updateAllowedModels sends an empty body when nothing is passed", async () => {
      api.patch.mockResolvedValue({ data: {} });
      await service.updateAllowedModels("p");
      expect(api.patch).toHaveBeenCalledWith("/v1/projects/p/allowed-models", {});
    });

    it("resetAllowedModels DELETEs the route and unwraps data", async () => {
      api.delete.mockResolvedValue({ data: { name: "p", allowed_models: null } });
      const result = await service.resetAllowedModels("p");
      expect(api.delete).toHaveBeenCalledWith("/v1/projects/p/allowed-models");
      expect(result).toEqual({ name: "p", allowed_models: null });
    });

    it("rejects an empty project name", async () => {
      await expect(service.updateAllowedModels("")).rejects.toThrow("must not be empty");
      await expect(service.resetAllowedModels("")).rejects.toThrow("must not be empty");
    });
  });

  describe("listProjects budget answers", () => {
    const ENFORCEMENT_OFF = {
      error: {
        message: "Project budget filtering requires budget enforcement provider configuration",
        details: null,
        help: null,
      },
    };

    it("maps the enforcement 400 of a has_assigned_budgets call to unavailable", async () => {
      const refused = new ApiError("refused", 400, ENFORCEMENT_OFF);
      api.get.mockRejectedValue(refused);

      const err = await service.listProjects({ has_assigned_budgets: true }).catch((e) => e);

      expect(err).toBeInstanceOf(ProjectBudgetError);
      expect(err.kind).toBe("unavailable");
      expect(err.status).toBe(400);
      expect(err.reason).toBe(ENFORCEMENT_OFF.error.message);
      expect(err.cause).toBe(refused);
    });

    it("maps the enforcement 400 of a budget_category call to unavailable", async () => {
      api.get.mockRejectedValue(new ApiError("refused", 400, ENFORCEMENT_OFF));

      const err = await service.listProjects({ budget_category: "cli" }).catch((e) => e);

      expect(err.kind).toBe("unavailable");
    });

    it("treats an empty budget_category as no filter: not sent, and its 400 is not mapped", async () => {
      const refused = new ApiError("refused", 400, ENFORCEMENT_OFF);
      api.get.mockRejectedValue(refused);

      const err = await service.listProjects({ budget_category: "" as unknown as "cli" }).catch((e) => e);

      expect(api.get.mock.calls[0][1]).not.toHaveProperty("budget_category");
      expect(err).toBe(refused);
    });

    it("leaves the enforcement 400 of an unfiltered call unchanged", async () => {
      const refused = new ApiError("refused", 400, ENFORCEMENT_OFF);
      api.get.mockRejectedValue(refused);

      expect(await service.listProjects({}).catch((e) => e)).toBe(refused);
    });

    it("leaves a filtered 400 with another message unchanged", async () => {
      const refused = new ApiError("bad sort", 400, { error: { message: "Invalid sort_by" } });
      api.get.mockRejectedValue(refused);

      expect(await service.listProjects({ has_assigned_budgets: true }).catch((e) => e)).toBe(
        refused,
      );
    });

    it("leaves a 403 on a filtered list unchanged: only enforcement is mapped here", async () => {
      const denied = new ApiError("Feature not available", 403, {
        error: {
          message: "Feature not available",
          details: "Budget management is not enabled for this customer.",
        },
      });
      api.get.mockRejectedValue(denied);

      expect(await service.listProjects({ has_assigned_budgets: true }).catch((e) => e)).toBe(
        denied,
      );
    });
  });

  describe("listProjects cost_center_ids", () => {
    const id1 = "11111111-1111-4111-8111-111111111111";
    const id2 = "22222222-2222-4222-8222-222222222222";

    it("sends the ids with a repeating serializer", async () => {
      api.get.mockResolvedValue({ data: [], pagination: {} });
      await service.listProjects({ cost_center_ids: [id1, id2] });
      const [, params, config] = api.get.mock.calls[0];
      expect(params.cost_center_ids).toEqual([id1, id2]);
      expect(config).toEqual({ paramsSerializer: { indexes: null } });
    });

    it("omits the parameter when the list is empty", async () => {
      api.get.mockResolvedValue({ data: [], pagination: {} });
      await service.listProjects({ cost_center_ids: [] });
      expect(api.get.mock.calls[0][1]).not.toHaveProperty("cost_center_ids");
      expect(api.get.mock.calls[0]).toHaveLength(2);
    });

    it("rejects an invalid UUID before the request", async () => {
      await expect(service.listProjects({ cost_center_ids: ["nope"] })).rejects.toBeInstanceOf(
        ZodError,
      );
      expect(api.get).not.toHaveBeenCalled();
    });

    it("serializes repeated keys with axios (no brackets)", () => {
      const axios = require("axios");
      const uri = axios.getUri({
        url: "/v1/projects",
        params: { page: 0, cost_center_ids: [id1, id2] },
        paramsSerializer: { indexes: null },
      });
      expect(uri).toBe(`/v1/projects?page=0&cost_center_ids=${id1}&cost_center_ids=${id2}`);
    });
  });

  describe("listProjects", () => {
    it("types the spending summary object on list items", async () => {
      const item: import("../../../src/models/project").ProjectListItem = {
        name: "p",
        project_type: "shared",
        user_count: 1,
        admin_count: 1,
        spending: {
          current_spending: 1.5,
          budget_limit: 10,
          total_percent: 15,
          spend_unavailable: false,
          spend_partial: true,
          spend_missing_amount: null,
        },
      };
      api.get.mockResolvedValue({ data: [item], pagination: {} });
      const result = await service.listProjects({ include_spending: true });
      expect(result.data[0].spending?.current_spending).toBe(1.5);
      expect(result.data[0].spending?.spend_partial).toBe(true);
    });

    it("keeps absent spending undefined, not zero", async () => {
      api.get.mockResolvedValue({
        data: [{ name: "p", project_type: "shared", user_count: 1, admin_count: 1 }],
        pagination: {},
      });
      const result = await service.listProjects();
      expect(result.data[0].spending).toBeUndefined();
    });

    it("sends include_spending as True only when asked", async () => {
      api.get.mockResolvedValue({ data: [], pagination: {} });

      await service.listProjects();
      expect(api.get.mock.calls[0][1]).not.toHaveProperty("include_spending");

      await service.listProjects({ include_spending: false });
      expect(api.get.mock.calls[1][1]).not.toHaveProperty("include_spending");

      await service.listProjects({ include_spending: true });
      expect(api.get.mock.calls[2][1].include_spending).toBe("True");
    });

    it("sends budget_category only when set", async () => {
      api.get.mockResolvedValue({ data: [], pagination: {} });

      await service.listProjects();
      expect(api.get.mock.calls[0][1]).not.toHaveProperty("budget_category");

      await service.listProjects({ budget_category: "premium_models" });
      expect(api.get.mock.calls[1][1].budget_category).toBe("premium_models");
    });

    it("sends the default query and returns the raw body", async () => {
      const body = { data: [], pagination: { total: 0, page: 0, per_page: 20 } };
      api.get.mockResolvedValue(body);

      const result = await service.listProjects();

      expect(api.get).toHaveBeenCalledWith("/v1/projects", {
        page: 0,
        per_page: 20,
        include_counters: "True",
        include_budgets: "False",
        has_assigned_budgets: "False",
        sort_order: "asc",
      });
      expect(result).toBe(body);
    });

    it("adds search and sort_by only when set", async () => {
      api.get.mockResolvedValue({ data: [], pagination: {} });

      await service.listProjects({
        search: "x",
        sort_by: "name",
        sort_order: "desc",
        page: 2,
        per_page: 50,
        include_counters: false,
        include_budgets: true,
        has_assigned_budgets: true,
      });

      expect(api.get).toHaveBeenCalledWith("/v1/projects", {
        page: 2,
        per_page: 50,
        include_counters: "False",
        include_budgets: "True",
        has_assigned_budgets: "True",
        sort_order: "desc",
        search: "x",
        sort_by: "name",
      });
    });
  });

  describe("updateProject", () => {
    it("always sends both clear flags", async () => {
      api.patch.mockResolvedValue({ data: { name: "n" } });

      const result = await service.updateProject("p", {
        display_name: "D",
        description: undefined,
      });

      expect(api.patch).toHaveBeenCalledWith("/v1/projects/p", {
        display_name: "D",
        clear_description: false,
        clear_cost_center: false,
      });
      expect(result).toEqual({ name: "n" });
    });

    it("passes explicit clear flags and other fields", async () => {
      api.patch.mockResolvedValue({});

      await service.updateProject("p", {
        clear_description: true,
        cli_analytics_enabled: false,
        enforce_member_spend_limits: true,
      });

      expect(api.patch).toHaveBeenCalledWith("/v1/projects/p", {
        clear_description: true,
        clear_cost_center: false,
        cli_analytics_enabled: false,
        enforce_member_spend_limits: true,
      });
    });
  });

  it("deleteProject encodes the name and unwraps data", async () => {
    api.delete.mockResolvedValue({ data: { message: "ok", name: "x/assignments" } });

    const result = await service.deleteProject("x/assignments");

    expect(api.delete).toHaveBeenCalledWith("/v1/projects/x%2Fassignments");
    expect(result).toEqual({ message: "ok", name: "x/assignments" });
  });

  it("transferOwnership puts the user id and returns the raw body", async () => {
    const body = { data: "kept", name: "p", created_by: "u", message: "m" };
    api.put.mockResolvedValue(body);

    const result = await service.transferOwnership("p q", "u/1");

    expect(api.put).toHaveBeenCalledWith("/v1/projects/p%20q/ownership", { user_id: "u/1" });
    expect(result).toBe(body);
  });

  it("assignUserToProject defaults is_project_admin to false", async () => {
    api.post.mockResolvedValue({ data: { message: "m" } });

    const result = await service.assignUserToProject("p", "u1");

    expect(api.post).toHaveBeenCalledWith("/v1/projects/p/assignment", {
      user_id: "u1",
      is_project_admin: false,
    });
    expect(result).toEqual({ message: "m" });
  });

  it("assignUserToProject sends the admin flag", async () => {
    api.post.mockResolvedValue({});
    await service.assignUserToProject("p", "u1", true);
    expect(api.post).toHaveBeenCalledWith("/v1/projects/p/assignment", {
      user_id: "u1",
      is_project_admin: true,
    });
  });

  it("updateUserProjectAssignment puts to the encoded user url", async () => {
    api.put.mockResolvedValue({ data: { message: "m" } });

    const result = await service.updateUserProjectAssignment("p", "a/b", true);

    expect(api.put).toHaveBeenCalledWith("/v1/projects/p/assignment/a%2Fb", {
      is_project_admin: true,
    });
    expect(result).toEqual({ message: "m" });
  });

  it("removeUserFromProject deletes the encoded user url", async () => {
    api.delete.mockResolvedValue({ data: { message: "m" } });

    const result = await service.removeUserFromProject("p", "a/b");

    expect(api.delete).toHaveBeenCalledWith("/v1/projects/p/assignment/a%2Fb");
    expect(result).toEqual({ message: "m" });
  });

  describe("bulkAssignUsersToProject", () => {
    it("posts users and unwraps data", async () => {
      api.post.mockResolvedValue({ data: { total: 1 } });
      const u = users(1);

      const result = await service.bulkAssignUsersToProject("p", u);

      expect(api.post).toHaveBeenCalledWith("/v1/projects/p/assignments", { users: u });
      expect(result).toEqual({ total: 1 });
    });

    it("accepts 1000 users", async () => {
      api.post.mockResolvedValue({});
      await service.bulkAssignUsersToProject("p", users(1000));
      expect(api.post).toHaveBeenCalledTimes(1);
    });

    it.each([0, 1001])("rejects %i users without a request", async (n) => {
      await expect(service.bulkAssignUsersToProject("p", users(n))).rejects.toBeInstanceOf(
        ZodError,
      );
      expect(api.post).not.toHaveBeenCalled();
    });
  });

  describe("bulkRemoveUsersFromProject", () => {
    it("deletes with a repeated-key serializer", async () => {
      api.delete.mockResolvedValue({ data: { total: 100 } });

      const result = await service.bulkRemoveUsersFromProject("p", ids(100));

      const [path, cfg] = api.delete.mock.calls[0];
      expect(path).toBe("/v1/projects/p/assignments");
      expect(cfg.params).toEqual({ user_id: ids(100) });
      const query: string = cfg.paramsSerializer(cfg.params);
      expect(query).toBe(
        ids(100)
          .map((i) => `user_id=${i}`)
          .join("&"),
      );
      expect(query).not.toContain("[]");
      expect(result).toEqual({ total: 100 });
    });

    it.each([0, 101])("rejects %i ids without a request", async (n) => {
      await expect(service.bulkRemoveUsersFromProject("p", ids(n))).rejects.toBeInstanceOf(
        ZodError,
      );
      expect(api.delete).not.toHaveBeenCalled();
    });
  });

  describe("csv", () => {
    it.each<["validateUsersFromCsv" | "importUsersFromCsv", string]>([
      ["validateUsersFromCsv", "/v1/projects/p/import-users/validate"],
      ["importUsersFromCsv", "/v1/projects/p/import-users"],
    ])("%s uploads multipart", async (method, url) => {
      api.postMultipart.mockResolvedValue({ data: { users: [] } });

      const result = await service[method]("p", Buffer.from("email,role"));

      const [calledUrl, form] = api.postMultipart.mock.calls[0];
      expect(calledUrl).toBe(url);
      expect(form.getBuffer().toString()).toContain('filename="users.csv"');
      expect(form.getBuffer().toString()).toContain('name="file"');
      expect(form.getBuffer().toString()).toContain("Content-Type: text/csv");
      expect(result).toEqual({ users: [] });
    });

    it("uses a custom filename", async () => {
      api.postMultipart.mockResolvedValue({});
      await service.importUsersFromCsv("p", Buffer.from("x"), "a.csv");
      expect(api.postMultipart.mock.calls[0][1].getBuffer().toString()).toContain(
        'filename="a.csv"',
      );
    });
  });

  describe("projectExists", () => {
    it("returns true on success", async () => {
      api.get.mockResolvedValue({ data: { name: "p" } });
      await expect(service.projectExists("p")).resolves.toBe(true);
    });

    it("returns false on NotFoundError", async () => {
      api.get.mockRejectedValue(new NotFoundError("Resource", "unknown"));
      await expect(service.projectExists("p")).resolves.toBe(false);
    });

    it.each([new ApiError("unauthorized", 401), new ApiError("boom", 500), new Error("network")])(
      "rethrows %s",
      async (err) => {
        api.get.mockRejectedValue(err);
        await expect(service.projectExists("p")).rejects.toBe(err);
      },
    );
  });
});
