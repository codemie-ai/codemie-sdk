import { beforeEach, describe, expect, it, jest } from "@jest/globals";
import { Readable } from "node:stream";
import { NotFoundError } from "../../../src/exceptions/exceptions";
import {
  HostedAppError,
  HostedAppNotFoundError,
  InvalidRequestError,
  NotManagerError,
  RevisionConflictError,
} from "../../../src/exceptions/hosted";
import type {
  HostedApplication,
  HostedApplicationListParams,
  HostedApplicationVersion,
} from "../../../src/models/hosted_application";
import { HostedApplicationService } from "../../../src/services/hosted_application";
import { managesApp } from "../../../src/utils/hosted";
import { ApiRequestHandler } from "../../../src/utils/http";
import { hostedFailure, hostedNotFound } from "../hosted_fixtures";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

const BASE = "/v1/hosted-applications";
const KEY_RULE = /^[A-Za-z0-9._:-]{16,128}$/;
const MARKER = "codemie-cli/0.1.0";
const CALLER_KEY = "caller-key-000000000001";
const GIVEN_ETAG = "given-etag";
const SHA = "a".repeat(64);
const CAPABILITIES_PATH = `${BASE}/capabilities`;
// A start reads the capabilities first; this account may create and the limits admit the test files.
const OPEN_CAPABILITIES = {
  create: true,
  view: true,
  disabled_reason: null,
  launch_policy: null,
  limits: { html_bytes: 20 * 1024 ** 2, zip_bytes: 100 * 1024 ** 2 },
};

const app: HostedApplication = {
  id: "app-1",
  name: "Demo",
  shared: false,
  is_global: false,
  categories: [],
  user_abilities: ["read", "write"],
  can_share: true,
  can_moderate: false,
  suspended: false,
  has_active_version: false,
  has_cover: false,
  revision: 3,
  etag: "app-etag-3",
};

const viewerApp: HostedApplication = { ...app, user_abilities: ["read"], etag: undefined };

const version: HostedApplicationVersion = {
  id: "ver-1",
  sequence: 1,
  validation_state: "uploading",
  can_preview: false,
  can_activate: false,
  requested_configuration: {},
  etag: "version-etag-5",
  upload: { etag: "upload-etag-7", generation: 2 },
};

type Verb = "get" | "post" | "put" | "patch" | "delete";

describe("HostedApplicationService", () => {
  const domain = "https://your-codemie-host.example.com";
  let api: jest.Mocked<ApiRequestHandler>;
  let service: HostedApplicationService;

  const mockOf = (verb: Verb) => api[verb] as unknown as jest.Mock;
  /** Write headers sent on a call: DELETE takes them third, the other verbs fourth. */
  const headersOf = (verb: Verb, call = 0): Record<string, string> => {
    const args = mockOf(verb).mock.calls[call];
    return args[verb === "delete" ? 2 : 3] as Record<string, string>;
  };
  const transportCalls = () =>
    (["get", "post", "put", "patch", "delete"] as Verb[]).reduce(
      (total, verb) => total + mockOf(verb).mock.calls.length,
      0,
    );

  beforeEach(() => {
    api = {
      get: jest.fn(),
      post: jest.fn(),
      put: jest.fn(),
      patch: jest.fn(),
      delete: jest.fn(),
      getStream: jest.fn(),
    } as unknown as jest.Mocked<ApiRequestHandler>;
    (ApiRequestHandler as unknown as jest.Mock).mockImplementation(() => api);
    service = new HostedApplicationService(
      { apiDomain: domain, token: "t" },
      { clientMarker: MARKER },
    );
  });

  describe("requests and headers", () => {
    const given = { if_match: GIVEN_ETAG, idempotency_key: CALLER_KEY };
    const writes: Array<{
      name: string;
      run: (s: HostedApplicationService) => Promise<unknown>;
      verb: Verb;
      path: string;
      body?: unknown;
      ifMatch?: string;
    }> = [
      {
        name: "createApplication",
        run: (s) =>
          s.createApplication(
            {
              name: "Demo",
              description: "An app",
              project: "demo",
              shared: true,
              categories: ["c1"],
            },
            { idempotency_key: CALLER_KEY },
          ),
        verb: "post",
        path: BASE,
        body: {
          name: "Demo",
          description: "An app",
          project: "demo",
          shared: true,
          categories: ["c1"],
        },
      },
      {
        name: "updateApplication",
        run: (s) =>
          s.updateApplication("app-1", { name: "Renamed", description: undefined }, given),
        verb: "patch",
        path: `${BASE}/app-1`,
        body: { name: "Renamed" },
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "deleteApplication",
        run: (s) => s.deleteApplication("app-1", given),
        verb: "delete",
        path: `${BASE}/app-1`,
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "startVersion",
        run: (s) =>
          s.startVersion(
            "app-1",
            {
              filename: "site.zip",
              artifact_kind: "zip",
              byte_size: 10,
              sha256: SHA,
              site_root_hint: undefined,
            },
            given,
          ),
        verb: "post",
        path: `${BASE}/app-1/versions`,
        body: { filename: "site.zip", artifact_kind: "zip", byte_size: 10, sha256: SHA },
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "completeVersion",
        run: (s) =>
          s.completeVersion(
            "app-1",
            "ver-1",
            { upload_id: "up-1", sha256: SHA, generation: 1 },
            given,
          ),
        verb: "post",
        path: `${BASE}/app-1/versions/ver-1/complete`,
        body: { upload_id: "up-1", sha256: SHA, generation: 1 },
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "configureVersion",
        run: (s) =>
          s.configureVersion(
            "app-1",
            "ver-1",
            {
              site_root: "dist",
              entrypoint_path: "dist/index.html",
              routing_mode: "spa_history",
              candidate_manifest_digest: "d1",
              configuration_revision: 2,
            },
            given,
          ),
        verb: "put",
        path: `${BASE}/app-1/versions/ver-1/configuration`,
        body: {
          site_root: "dist",
          entrypoint_path: "dist/index.html",
          routing_mode: "spa_history",
          candidate_manifest_digest: "d1",
          configuration_revision: 2,
        },
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "activate",
        run: (s) => s.activate("app-1", { version_id: "ver-1" }, given),
        verb: "post",
        path: `${BASE}/app-1/activate`,
        body: { version_id: "ver-1" },
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "cancelVersion",
        run: (s) => s.cancelVersion("app-1", "ver-1", given),
        verb: "post",
        path: `${BASE}/app-1/versions/ver-1/cancel`,
        body: {},
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "retryVersion",
        run: (s) => s.retryVersion("app-1", "ver-1", given),
        verb: "post",
        path: `${BASE}/app-1/versions/ver-1/retry`,
        body: {},
        ifMatch: GIVEN_ETAG,
      },
      {
        name: "resetUpload",
        run: (s) => s.resetUpload("app-1", "ver-1", { generation: 3 }, given),
        verb: "post",
        path: `${BASE}/app-1/versions/ver-1/reset-upload`,
        body: { generation: 3 },
        ifMatch: GIVEN_ETAG,
      },
    ];

    it.each(writes)("$name sends its verb, path, body and write headers", async (write) => {
      const readsCapabilities = write.name === "startVersion";
      if (readsCapabilities) api.get.mockResolvedValueOnce(OPEN_CAPABILITIES as never);
      mockOf(write.verb).mockResolvedValueOnce({ ok: true } as never);

      const result = await write.run(service);

      expect(result).toEqual({ ok: true });
      expect(transportCalls()).toBe(readsCapabilities ? 2 : 1);
      const expectedHeaders: Record<string, string> = {
        "Content-Type": "application/json",
        "Idempotency-Key": CALLER_KEY,
        "X-CodeMie-Client": MARKER,
        ...(write.ifMatch ? { "If-Match": write.ifMatch } : {}),
      };
      if (write.verb === "delete") {
        expect(mockOf("delete")).toHaveBeenCalledWith(write.path, {}, expectedHeaders);
      } else {
        expect(mockOf(write.verb)).toHaveBeenCalledWith(
          write.path,
          write.body,
          {},
          expectedHeaders,
        );
      }
    });

    it("createApplication sends no If-Match", async () => {
      api.post.mockResolvedValueOnce(app as never);

      await service.createApplication({ name: "Demo", description: "An app", project: "demo" });

      expect(headersOf("post")).not.toHaveProperty("If-Match");
    });

    it.each([
      [
        "capabilities",
        (s: HostedApplicationService) => s.capabilities(),
        `${BASE}/capabilities`,
        undefined,
      ],
      [
        "getApplication",
        (s: HostedApplicationService) => s.getApplication("app-1"),
        `${BASE}/app-1`,
        undefined,
      ],
      [
        "getVersion",
        (s: HostedApplicationService) => s.getVersion("app-1", "ver-1"),
        `${BASE}/app-1/versions/ver-1`,
        undefined,
      ],
      [
        "listVersions",
        (s: HostedApplicationService) => s.listVersions("app-1", { limit: 5, cursor: "next" }),
        `${BASE}/app-1/versions`,
        { limit: 5, cursor: "next" },
      ],
      [
        "getVersionValidation",
        (s: HostedApplicationService) => s.getVersionValidation("app-1", "ver-1", { offset: 100 }),
        `${BASE}/app-1/versions/ver-1/validation`,
        { offset: 100 },
      ],
    ])("%s is a GET on its route with no key and no marker", async (_name, run, path, params) => {
      api.get.mockResolvedValueOnce({ id: "x" } as never);

      await run(service);

      expect(api.get).toHaveBeenCalledTimes(1);
      expect(mockOf("get").mock.calls[0]).toEqual([path, params, {}]);
    });

    it("quotes every path segment", async () => {
      api.get.mockResolvedValueOnce(version as never);

      await service.getVersion("a/b c", "v?1");

      expect(mockOf("get").mock.calls[0][0]).toBe(`${BASE}/a%2Fb%20c/versions/v%3F1`);
    });

    it("generates a key that matches the rule when the caller gives none", async () => {
      api.post.mockResolvedValue(app as never);

      await service.createApplication({ name: "Demo", description: "An app", project: "demo" });
      await service.createApplication({ name: "Demo", description: "An app", project: "demo" });

      const first = headersOf("post", 0)["Idempotency-Key"];
      const second = headersOf("post", 1)["Idempotency-Key"];
      expect(first).toMatch(KEY_RULE);
      expect(second).toMatch(KEY_RULE);
      expect(first).not.toBe(second);
    });

    it.each([
      [
        "createApplication",
        (s: HostedApplicationService, key: string) =>
          s.createApplication(
            { name: "D", description: "d", project: "p" },
            { idempotency_key: key },
          ),
      ],
      [
        "updateApplication (would self-read)",
        (s: HostedApplicationService, key: string) =>
          s.updateApplication("app-1", { name: "D" }, { idempotency_key: key }),
      ],
      [
        "resetUpload (would read the upload)",
        (s: HostedApplicationService, key: string) =>
          s.resetUpload("app-1", "ver-1", {}, { idempotency_key: key }),
      ],
    ])("%s refuses a malformed key before any call", async (_name, run) => {
      for (const key of ["short", "has space in the key!", "x".repeat(129), ""]) {
        const error = await run(service, key).catch((e: unknown) => e);

        expect(error).toBeInstanceOf(InvalidRequestError);
        expect((error as InvalidRequestError).code).toBe("INVALID_IDEMPOTENCY_KEY");
      }
      expect(transportCalls()).toBe(0);
    });
  });

  describe("revisions and replay", () => {
    it.each([
      [
        "updateApplication",
        "patch" as Verb,
        (s: HostedApplicationService) => s.updateApplication("app-1", { name: "N" }),
      ],
      [
        "deleteApplication",
        "delete" as Verb,
        (s: HostedApplicationService) => s.deleteApplication("app-1"),
      ],
      [
        "startVersion",
        "post" as Verb,
        (s: HostedApplicationService) =>
          s.startVersion("app-1", { filename: "index.html", artifact_kind: "html", byte_size: 5 }),
      ],
      [
        "activate",
        "post" as Verb,
        (s: HostedApplicationService) => s.activate("app-1", { version_id: "ver-1" }),
      ],
    ])("%s reads the app first and sends its etag as If-Match", async (_name, verb, run) => {
      const readsCapabilities = _name === "startVersion";
      if (readsCapabilities) api.get.mockResolvedValueOnce(OPEN_CAPABILITIES as never);
      api.get.mockResolvedValueOnce(app as never);
      mockOf(verb).mockResolvedValueOnce({} as never);

      await run(service);

      const appRead = [`${BASE}/app-1`, undefined, {}];
      expect(mockOf("get").mock.calls).toEqual(
        readsCapabilities ? [[CAPABILITIES_PATH, undefined, {}], appRead] : [appRead],
      );
      expect(headersOf(verb)["If-Match"]).toBe(app.etag);
      expect(mockOf("get").mock.invocationCallOrder.at(-1)).toBeLessThan(
        mockOf(verb).mock.invocationCallOrder[0],
      );
    });

    it.each([
      [
        "completeVersion",
        "post" as Verb,
        (s: HostedApplicationService) =>
          s.completeVersion("app-1", "ver-1", { upload_id: "up-1", sha256: SHA, generation: 1 }),
      ],
      [
        "configureVersion",
        "put" as Verb,
        (s: HostedApplicationService) =>
          s.configureVersion("app-1", "ver-1", {
            site_root: "",
            entrypoint_path: "index.html",
            routing_mode: "static",
            candidate_manifest_digest: "d1",
            configuration_revision: 1,
          }),
      ],
      [
        "cancelVersion",
        "post" as Verb,
        (s: HostedApplicationService) => s.cancelVersion("app-1", "ver-1"),
      ],
      [
        "retryVersion",
        "post" as Verb,
        (s: HostedApplicationService) => s.retryVersion("app-1", "ver-1"),
      ],
    ])("%s reads the version first and sends its etag as If-Match", async (_name, verb, run) => {
      api.get.mockResolvedValueOnce(version as never);
      mockOf(verb).mockResolvedValueOnce({} as never);

      await run(service);

      expect(mockOf("get").mock.calls).toEqual([[`${BASE}/app-1/versions/ver-1`, undefined, {}]]);
      expect(headersOf(verb)["If-Match"]).toBe(version.etag);
    });

    it("raises NotManagerError after one call when the app read has no etag", async () => {
      api.get.mockResolvedValueOnce(viewerApp as never);

      const error = await service
        .updateApplication("app-1", { name: "N" })
        .catch((e: unknown) => e);

      expect(error).toBeInstanceOf(NotManagerError);
      expect(transportCalls()).toBe(1);
    });

    it("raises NotManagerError after one call when the version read has no etag", async () => {
      api.get.mockResolvedValueOnce({ ...version, etag: null } as never);

      const error = await service.cancelVersion("app-1", "ver-1").catch((e: unknown) => e);

      expect(error).toBeInstanceOf(NotManagerError);
      expect(transportCalls()).toBe(1);
    });

    it("maps a 404 on the self-read to HostedAppNotFoundError and sends no write", async () => {
      api.get.mockRejectedValueOnce(hostedNotFound(`${BASE}/app-1`, "Application not found") as never);

      const error = await service.deleteApplication("app-1").catch((e: unknown) => e);

      expect(error).toBeInstanceOf(HostedAppNotFoundError);
      expect(error).not.toBeInstanceOf(NotManagerError);
      expect((error as HostedAppNotFoundError).cause).toBeInstanceOf(NotFoundError);
      expect(api.delete).not.toHaveBeenCalled();
    });

    it("exposes the key and If-Match it sent, and a retry with both sends identical headers", async () => {
      api.get.mockResolvedValueOnce(app as never);
      api.patch
        .mockRejectedValueOnce(hostedFailure("REVISION_CONFLICT", 409) as never)
        .mockResolvedValueOnce(app as never);

      const error = (await service
        .updateApplication("app-1", { name: "N" })
        .catch((e: unknown) => e)) as RevisionConflictError;

      expect(error).toBeInstanceOf(RevisionConflictError);
      expect(error.code).toBe("REVISION_CONFLICT");
      expect(error.statusCode).toBe(409);
      expect(error.idempotencyKey).toBe(headersOf("patch", 0)["Idempotency-Key"]);
      expect(error.idempotencyKey).toMatch(KEY_RULE);
      expect(error.ifMatch).toBe(app.etag);

      await service.updateApplication(
        "app-1",
        { name: "N" },
        { if_match: error.ifMatch, idempotency_key: error.idempotencyKey },
      );

      expect(headersOf("patch", 1)).toEqual(headersOf("patch", 0));
      expect(api.get).toHaveBeenCalledTimes(1);
    });

    it("gives RevisionConflictError for a 409 REVISION_CONFLICT with the caller's values", async () => {
      api.post.mockRejectedValueOnce(hostedFailure("REVISION_CONFLICT", 409) as never);

      const error = (await service
        .activate(
          "app-1",
          { version_id: "ver-1" },
          { if_match: GIVEN_ETAG, idempotency_key: CALLER_KEY },
        )
        .catch((e: unknown) => e)) as RevisionConflictError;

      expect(error).toBeInstanceOf(RevisionConflictError);
      expect(error.message).toBe("backend says REVISION_CONFLICT");
      expect(error.idempotencyKey).toBe(CALLER_KEY);
      expect(error.ifMatch).toBe(GIVEN_ETAG);
    });

    it("maps an unknown backend code to HostedAppError", async () => {
      api.post.mockRejectedValueOnce(hostedFailure("QUOTA_EXCEEDED", 409) as never);

      const error = (await service
        .createApplication({ name: "D", description: "d", project: "p" })
        .catch((e: unknown) => e)) as HostedAppError;

      expect(error.constructor).toBe(HostedAppError);
      expect(error.code).toBe("QUOTA_EXCEEDED");
    });

    it("lets errors that are not API errors through untouched", async () => {
      const failure = new TypeError("socket hang up");
      api.post.mockRejectedValueOnce(failure as never);

      await expect(
        service.createApplication({ name: "D", description: "d", project: "p" }),
      ).rejects.toBe(failure);
    });
  });

  describe("catalog and upload calls", () => {
    it("listApplications repeats list filters with paramsSerializer indexes null", async () => {
      api.get.mockResolvedValueOnce({ items: [], next_cursor: null } as never);

      await service.listApplications({ project: ["a", "b"], category: ["c"] });

      expect(api.get).toHaveBeenCalledWith(
        BASE,
        { project: ["a", "b"], category: ["c"] },
        { paramsSerializer: { indexes: null } },
      );
    });

    it("listApplications refuses a filter it does not know and sends nothing", async () => {
      const filters = { statuss: "draft" } as unknown as HostedApplicationListParams;

      const error = await service.listApplications(filters).catch((err: unknown) => err);

      expect(error).toBeInstanceOf(InvalidRequestError);
      expect((error as InvalidRequestError).message).toMatch(/statuss/);
      expect(api.get).not.toHaveBeenCalled();
    });

    it("listApplications sends only the filters given, as snake_case keys", async () => {
      api.get.mockResolvedValueOnce({ items: [] } as never);

      await service.listApplications({
        scope: "mine",
        q: "demo",
        limit: 10,
        cursor: undefined,
        sort: "name_asc",
        artifact_kind: "zip",
        version_state: "accepted",
        created_by: "Jane",
        shared: "project",
        status: "draft",
      });

      expect(mockOf("get").mock.calls[0][1]).toEqual({
        scope: "mine",
        q: "demo",
        limit: 10,
        sort: "name_asc",
        artifact_kind: "zip",
        version_state: "accepted",
        created_by: "Jane",
        shared: "project",
        status: "draft",
      });
      expect(mockOf("get").mock.calls[0]).toHaveLength(3);
    });

    it("uploadArtifact PUTs octet-stream with the upload If-Match, the generation and no key", async () => {
      const bytes = Buffer.from("<html></html>");
      api.put.mockResolvedValueOnce({ state: "stored" } as never);

      await service.uploadArtifact("app-1", "ver-1", bytes, {
        upload_etag: "upload-etag-7",
        generation: 2,
      });

      expect(api.put).toHaveBeenCalledWith(
        `${BASE}/app-1/versions/ver-1/artifact`,
        bytes,
        { maxBodyLength: Number.POSITIVE_INFINITY, maxContentLength: Number.POSITIVE_INFINITY },
        {
          "Content-Type": "application/octet-stream",
          "If-Match": "upload-etag-7",
          "X-Upload-Generation": "2",
          "X-CodeMie-Client": MARKER,
        },
      );
      expect(headersOf("put")).not.toHaveProperty("Idempotency-Key");
      expect(api.get).not.toHaveBeenCalled();
    });

    it("uploadArtifact passes a stream through and maps a failure with the upload If-Match", async () => {
      const body = Readable.from([Buffer.from("zip")]);
      api.put.mockRejectedValueOnce(hostedFailure("UPLOAD_TOO_LARGE", 413) as never);

      const error = (await service
        .uploadArtifact("app-1", "ver-1", body, { upload_etag: "upload-etag-7", generation: 2 })
        .catch((e: unknown) => e)) as HostedAppError;

      expect(mockOf("put").mock.calls[0][1]).toBe(body);
      expect(error.name).toBe("UploadTooLargeError");
      expect(error.ifMatch).toBe("upload-etag-7");
      expect(error.idempotencyKey).toBeUndefined();
    });

    it("resetUpload reads getVersion().upload for the generation and the upload etag", async () => {
      api.get.mockResolvedValueOnce(version as never);
      api.post.mockResolvedValueOnce({ version_id: "ver-1", generation: 3 } as never);

      await service.resetUpload("app-1", "ver-1");

      expect(mockOf("get").mock.calls).toEqual([[`${BASE}/app-1/versions/ver-1`, undefined, {}]]);
      expect(mockOf("post").mock.calls[0][0]).toBe(`${BASE}/app-1/versions/ver-1/reset-upload`);
      expect(mockOf("post").mock.calls[0][1]).toEqual({ generation: 2 });
      expect(headersOf("post")["If-Match"]).toBe("upload-etag-7");
      expect(headersOf("post")["Idempotency-Key"]).toMatch(KEY_RULE);
    });

    it("resetUpload keeps the caller's generation and reads only the missing etag", async () => {
      api.get.mockResolvedValueOnce(version as never);
      api.post.mockResolvedValueOnce({} as never);

      await service.resetUpload("app-1", "ver-1", { generation: 9 });

      expect(api.get).toHaveBeenCalledTimes(1);
      expect(mockOf("post").mock.calls[0][1]).toEqual({ generation: 9 });
      expect(headersOf("post")["If-Match"]).toBe("upload-etag-7");
    });

    it("resetUpload raises HostedAppError when the version has no upload", async () => {
      api.get.mockResolvedValueOnce({ ...version, upload: null } as never);

      const error = await service.resetUpload("app-1", "ver-1").catch((e: unknown) => e);

      expect(error).toBeInstanceOf(HostedAppError);
      expect(api.post).not.toHaveBeenCalled();
    });
  });

  describe("input validation", () => {
    type Run = (s: HostedApplicationService) => Promise<unknown>;
    const refused: Array<[string, Run]> = [
      ["listApplications with limit 0", (s) => s.listApplications({ limit: 0 })],
      ["listApplications with an unknown sharing", (s) => s.listApplications({ shared: "yes" })],
      ["listApplications with an unknown status", (s) => s.listApplications({ status: "active" })],
      ["listApplications with a project that is not a list", (s) =>
        s.listApplications({ project: "a" as never })],
      ["createApplication without a name", (s) =>
        s.createApplication({ description: "d", project: "p" } as never)],
      ["createApplication with 4 categories", (s) =>
        s.createApplication({ name: "D", description: "d", project: "p", categories: ["a", "b", "c", "d"] })],
      ["updateApplication with a shared that is not a boolean", (s) =>
        s.updateApplication("app-1", { shared: "yes" as never }, { if_match: GIVEN_ETAG })],
      ["startVersion with a negative size", (s) =>
        s.startVersion("app-1", { filename: "index.html", artifact_kind: "html", byte_size: -1 })],
      ["startVersion with an unknown artifact kind", (s) =>
        s.startVersion("app-1", { filename: "index.html", artifact_kind: "pdf" as never, byte_size: 5 })],
      ["listVersions with a fractional limit", (s) => s.listVersions("app-1", { limit: 1.5 })],
    ];

    it.each(refused)("%s is refused locally with InvalidRequestError", async (_name, run) => {
      const error = await run(service).catch((e: unknown) => e);

      expect(error).toBeInstanceOf(InvalidRequestError);
      expect((error as InvalidRequestError).code).toBe("INVALID_REQUEST");
      expect((error as InvalidRequestError).fields.length).toBeGreaterThan(0);
      expect(transportCalls()).toBe(0);
    });

    it.each(["", ".", ".."])("refuses the path id %j before any call", async (id) => {
      const runs: Run[] = [
        (s) => s.getApplication(id),
        (s) => s.cancelVersion("app-1", id, { if_match: GIVEN_ETAG }),
        (s) => s.downloadOriginal(id),
      ];
      for (const run of runs) {
        const error = await run(service).catch((e: unknown) => e);

        expect(error).toBeInstanceOf(InvalidRequestError);
      }
      expect(transportCalls()).toBe(0);
      expect(api.getStream).not.toHaveBeenCalled();
    });

    it("keeps ids that only contain dots among other characters", async () => {
      api.get.mockResolvedValueOnce(app as never);

      await service.getApplication("...");

      expect(mockOf("get").mock.calls[0][0]).toBe(`${BASE}/...`);
    });
  });

  describe("client marker", () => {
    const markerHeaders = (headers: Record<string, string> | undefined) =>
      Object.keys(headers ?? {}).filter((name) => name.toLowerCase() === "x-codemie-client");

    it("is sent exactly once on writes and never on GETs", async () => {
      api.get.mockResolvedValue(app as never);
      api.patch.mockResolvedValueOnce(app as never);

      await service.updateApplication("app-1", { name: "N" });

      expect(markerHeaders(headersOf("patch"))).toEqual(["X-CodeMie-Client"]);
      expect(headersOf("patch")["X-CodeMie-Client"]).toBe(MARKER);
      expect(mockOf("get").mock.calls[0]).toHaveLength(3);
      expect(mockOf("get").mock.calls[0][2]).toEqual({});
    });

    it("is left out when none is configured", async () => {
      const plain = new HostedApplicationService({ apiDomain: domain, token: "t" });
      api.delete.mockResolvedValueOnce({ state: "purging" } as never);

      await plain.deleteApplication("app-1", { if_match: GIVEN_ETAG });

      expect(markerHeaders(headersOf("delete"))).toEqual([]);
      expect(headersOf("delete")["Content-Type"]).toBe("application/json");
    });

    it("refuses a marker with a line break", () => {
      expect(
        () =>
          new HostedApplicationService({ apiDomain: domain, token: "t" }, { clientMarker: "a\nb" }),
      ).toThrow();
    });
  });

  describe("managesApp", () => {
    it("is true only when the app carries an etag", () => {
      expect(managesApp(app)).toBe(true);
      expect(managesApp(viewerApp)).toBe(false);
      expect(managesApp({ ...app, etag: null })).toBe(false);
    });
  });
});
