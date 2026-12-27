import { jest, describe, expect, it, beforeEach } from "@jest/globals";
import { SkillService } from "../../../src/services/skill";
import { ApiRequestHandler } from "../../../src/utils/http";
import { ApiError, NotFoundError } from "../../../src/exceptions";
import type { SkillVersion, SkillVersionSummary } from "../../../src";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

describe("SkillService version history", () => {
  let service: SkillService;
  let apiHandler: jest.Mocked<ApiRequestHandler>;

  beforeEach(() => {
    apiHandler = {
      get: jest.fn(),
    } as unknown as jest.Mocked<ApiRequestHandler>;
    (ApiRequestHandler as jest.Mock).mockImplementation(() => apiHandler);
    service = new SkillService({
      apiDomain: "https://api.example.com",
      token: "t",
    });
  });

  const versions: SkillVersionSummary[] = [
    {
      version_number: 2,
      created_date: "2026-10-02T10:00:00Z",
      created_by: { id: "u1", username: "jdoe", name: "J Doe" },
      change_notes: "tighten wording",
      has_no_categories: false,
    },
    {
      version_number: 1,
      created_date: "2026-10-01T10:00:00Z",
      created_by: null,
      change_notes: null,
      has_no_categories: true,
    },
  ];

  describe("listVersions", () => {
    it("requests the first page by default", async () => {
      apiHandler.get.mockResolvedValueOnce({ versions: [] });

      await expect(service.listVersions("s1")).resolves.toEqual([]);

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/skills/s1/versions", {
        page: 0,
      });
    });

    it("sends page and per_page when given", async () => {
      apiHandler.get.mockResolvedValueOnce({ versions: [] });

      await service.listVersions("s1", { page: 2, per_page: 50 });

      expect(apiHandler.get).toHaveBeenCalledWith("/v1/skills/s1/versions", {
        page: 2,
        per_page: 50,
      });
    });

    it("returns the versions in the order received", async () => {
      apiHandler.get.mockResolvedValueOnce({ versions });

      await expect(service.listVersions("s1")).resolves.toEqual(versions);
    });

    it.each([{}, [], { versions: null }])(
      "rejects a body without a versions list: %j",
      async (body) => {
        apiHandler.get.mockResolvedValueOnce(body);

        const result = service.listVersions("s1");

        await expect(result).rejects.toThrow(ApiError);
      },
    );

    it("rejects a misspelled paging key without calling the API", async () => {
      const params = { perPage: 50 } as unknown as { per_page: number };

      await expect(service.listVersions("s1", params)).rejects.toThrow("perPage");

      expect(apiHandler.get).not.toHaveBeenCalled();
    });
  });

  it("gets one version", async () => {
    const version: SkillVersion = {
      version_number: 3,
      created_date: "2026-10-03T10:00:00Z",
      created_by: null,
      change_notes: null,
      name: "s",
      description: "d",
      content: "c",
      categories: ["engineering"],
      toolkits: [{ toolkit: "Git" }],
      mcp_servers: [{ name: "custom-server" }],
      companion_files: [
        {
          path: "docs/guide.md",
          mime_type: "text/markdown",
          encoding: "text",
          size_bytes: 12,
        },
      ],
      enabled_builtin_subagents: ["explore"],
      unresolved_requirements: [{ type: "mcp" }],
    };
    apiHandler.get.mockResolvedValueOnce(version);

    await expect(service.getVersion("s1", 3)).resolves.toEqual(version);

    expect(apiHandler.get).toHaveBeenCalledWith("/v1/skills/s1/versions/3");
  });

  it("compares two versions", async () => {
    const body = {
      version1: {},
      version2: {},
      differences: { content: { changed: true } },
    };
    apiHandler.get.mockResolvedValueOnce(body);

    await expect(service.compareVersions("s1", 1, 2)).resolves.toEqual(body);

    expect(apiHandler.get).toHaveBeenCalledWith("/v1/skills/s1/versions/1/compare/2");
  });

  it("gets a companion file of a version, sending the path as a query parameter", async () => {
    const file = {
      path: "docs/a b#1.md",
      mime_type: "text/markdown",
      encoding: "text",
      size_bytes: 5,
      content: "hello",
    };
    apiHandler.get.mockResolvedValueOnce(file);

    await expect(service.getVersionCompanionFile("s1", 3, "docs/a b#1.md")).resolves.toEqual(file);

    expect(apiHandler.get).toHaveBeenCalledWith(
      "/v1/skills/s1/versions/3/companion-files/content",
      {
        path: "docs/a b#1.md",
      },
    );
  });

  const reads: [string, (s: SkillService, id: string) => Promise<unknown>, unknown][] = [
    ["listVersions", (s, id) => s.listVersions(id), { versions: [{ version_number: "1" }] }],
    ["getVersion", (s, id) => s.getVersion(id, 1), { version_number: 1 }],
    ["compareVersions", (s, id) => s.compareVersions(id, 1, 2), { version1: {}, version2: {} }],
    ["getVersionCompanionFile", (s, id) => s.getVersionCompanionFile(id, 1, "a.md"), { path: "a" }],
  ];

  describe.each(reads)("%s", (_name, call, wrongShape) => {
    it.each(["", "<html></html>", null, [], {}, wrongShape])(
      "rejects a reply that is not the expected data: %j",
      async (body) => {
        apiHandler.get.mockResolvedValueOnce(body);

        await expect(call(service, "s1")).rejects.toThrow(ApiError);
      },
    );

    it("encodes the skill id in the path", async () => {
      apiHandler.get.mockRejectedValueOnce(new ApiError("stop"));

      await expect(call(service, "a/b?c#d")).rejects.toThrow("stop");

      expect(apiHandler.get.mock.calls[0][0]).toContain("/v1/skills/a%2Fb%3Fc%23d/versions");
    });
  });

  describe("errors", () => {
    const calls: [string, (s: SkillService) => Promise<unknown>][] = [
      ["listVersions", (s) => s.listVersions("s1")],
      ["getVersion", (s) => s.getVersion("s1", 1)],
      ["compareVersions", (s) => s.compareVersions("s1", 1, 2)],
      ["getVersionCompanionFile", (s) => s.getVersionCompanionFile("s1", 1, "a.md")],
    ];

    it.each(calls)("%s surfaces a refusal", async (_name, call) => {
      const refusal = new ApiError("refused", 403);
      apiHandler.get.mockRejectedValueOnce(refusal);

      await expect(call(service)).rejects.toBe(refusal);
    });

    it("getVersionCompanionFile surfaces a missing file", async () => {
      const missing = new NotFoundError("companion file", "a.md");
      apiHandler.get.mockRejectedValueOnce(missing);

      await expect(service.getVersionCompanionFile("s1", 1, "a.md")).rejects.toBe(missing);
    });
  });

  describe("version number on skill responses", () => {
    it.each([3, 0])("get exposes version %i with updatedDate", async (version) => {
      apiHandler.get.mockResolvedValueOnce({
        id: "s1",
        version,
        updatedDate: "2026-10-03T00:00:00Z",
      });

      const skill = await service.get("s1");

      expect([skill.version, skill.updatedDate]).toEqual([version, "2026-10-03T00:00:00Z"]);
    });

    it.each([3, 0])("list exposes version %i with updatedDate", async (version) => {
      apiHandler.get.mockResolvedValueOnce({
        skills: [{ id: "s1", version, updatedDate: "2026-10-03T00:00:00Z" }],
      });

      const [skill] = await service.list();

      expect([skill.version, skill.updatedDate]).toEqual([version, "2026-10-03T00:00:00Z"]);
    });
  });
});
