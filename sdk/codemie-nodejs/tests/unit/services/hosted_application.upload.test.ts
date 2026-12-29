import { afterEach, beforeEach, describe, expect, it, jest } from "@jest/globals";
import { createHash } from "node:crypto";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  AccountNotSupportedError,
  AuthenticationRequiredError,
  FeatureDisabledError,
  HostedAppError,
  HostedAppNotFoundError,
  IdempotencyConflictError,
  InvalidRequestError,
  ServiceBusyError,
  ServiceUnavailableError,
  UnsupportedArtifactError,
  UploadTooLargeError,
  ValidationTimeoutError,
} from "../../../src/exceptions/hosted";
import type {
  HostedApplicationVersion,
  HostedWriteOptions,
} from "../../../src/models/hosted_application";
import { HostedApplicationService } from "../../../src/services/hosted_application";
import { RETRYABLE_VALIDATION_CODES } from "../../../src/utils/hosted";
import { ApiRequestHandler } from "../../../src/utils/http";
import { hostedFailure, hostedNotFound, noAnswer } from "../hosted_fixtures";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

const BASE = "/v1/hosted-applications";
const MIB = 1024 * 1024;

// Capabilities bodies as the backend answers them: unavailable account, and an account that may create.
const UNAVAILABLE = {
  create: false,
  view: false,
  disabled_reason: "Application hosting is unavailable",
  launch_policy: null,
  limits: {},
};
const AVAILABLE = {
  create: true,
  view: true,
  disabled_reason: null,
  launch_policy: { mode: "sandboxed" },
  limits: {
    html_bytes: 20 * MIB,
    zip_bytes: 100 * MIB,
    expanded_bytes: 500 * MIB,
    file_bytes: 50 * MIB,
    files: 5000,
  },
};

const app = { id: "app-1", etag: "app-etag-3" };
const started = {
  version_id: "ver-1",
  sequence: 1,
  upload_id: "up-1",
  generation: 2,
  upload_etag: "upload-etag-1",
  version_etag: "version-etag-1",
  app_etag: "app-etag-3",
  limits: {},
};
const receipt = {
  upload_id: "up-1",
  generation: 2,
  state: "stored",
  received_bytes: 5,
  sha256: "x",
  upload_etag: "upload-etag-2",
  version_etag: "version-etag-2",
};
const queued = { job_id: "job-1", state: "queued", version_etag: "version-etag-3" };

function versionOf(
  state: string,
  details?: { error_code?: string; retry_count?: number },
): HostedApplicationVersion {
  return {
    id: "ver-1",
    sequence: 1,
    validation_state: state,
    can_preview: false,
    can_activate: false,
    requested_configuration: {},
    job: details ? { details } : null,
  };
}

describe("HostedApplicationService uploads and waits", () => {
  let api: jest.Mocked<ApiRequestHandler>;
  let service: HostedApplicationService;
  let dir: string;

  const requested = (verb: "get" | "post" | "put") =>
    (api[verb] as unknown as jest.Mock).mock.calls as unknown[][];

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
    service = new HostedApplicationService({
      apiDomain: "https://your-codemie-host.example.com",
      token: "t",
    });
    dir = mkdtempSync(join(tmpdir(), "hosted-upload-"));
  });

  afterEach(() => {
    jest.useRealTimers();
    rmSync(dir, { recursive: true, force: true });
  });

  describe("pre-check in startVersion", () => {
    const zip = (byte_size: number) => ({
      filename: "site.zip",
      artifact_kind: "zip" as const,
      byte_size,
    });

    it("refuses a 150 MiB ZIP against the 100 MiB limit after one request", async () => {
      api.get.mockResolvedValueOnce(AVAILABLE as never);

      await expect(service.startVersion("app-1", zip(150 * MIB))).rejects.toBeInstanceOf(
        UploadTooLargeError,
      );

      expect(requested("get")).toEqual([[`${BASE}/capabilities`, undefined, {}]]);
      expect(api.post).not.toHaveBeenCalled();
    });

    it("lets a ZIP at the limit reach the start request", async () => {
      api.get.mockResolvedValueOnce(AVAILABLE as never).mockResolvedValueOnce(app as never);
      api.post.mockResolvedValueOnce(started as never);

      await service.startVersion("app-1", zip(100 * MIB));

      expect(api.post).toHaveBeenCalledTimes(1);
    });

    it("refuses a .txt file as UnsupportedArtifactError", async () => {
      api.get.mockResolvedValueOnce(AVAILABLE as never);

      await expect(
        service.startVersion("app-1", {
          filename: "notes.txt",
          artifact_kind: "html",
          byte_size: 3,
        }),
      ).rejects.toBeInstanceOf(UnsupportedArtifactError);

      expect(api.get).toHaveBeenCalledTimes(1);
      expect(api.post).not.toHaveBeenCalled();
    });

    it("refuses an artifact_kind that differs from the extension, case-insensitively", async () => {
      api.get.mockResolvedValue(AVAILABLE as never);

      await expect(
        service.startVersion("app-1", {
          filename: "SITE.ZIP",
          artifact_kind: "html",
          byte_size: 3,
        }),
      ).rejects.toBeInstanceOf(UnsupportedArtifactError);
      api.get.mockResolvedValueOnce(AVAILABLE as never).mockResolvedValueOnce(app as never);
      api.post.mockResolvedValueOnce(started as never);
      await service.startVersion("app-1", {
        filename: "Page.HTM",
        artifact_kind: "html",
        byte_size: 3,
      });
      expect(api.post).toHaveBeenCalledTimes(1);
    });

    it("skips the size check when the limits are empty", async () => {
      api.get
        .mockResolvedValueOnce({ ...AVAILABLE, limits: {} } as never)
        .mockResolvedValueOnce(app as never);
      api.post.mockResolvedValueOnce(started as never);

      await service.startVersion("app-1", zip(900 * MIB));

      expect(api.post).toHaveBeenCalledTimes(1);
    });

    it("raises LIMITS_UNAVAILABLE when the limits lack the key of the type", async () => {
      api.get.mockResolvedValueOnce({ ...AVAILABLE, limits: { html_bytes: MIB } } as never);

      const error = await service.startVersion("app-1", zip(5)).catch((err) => err);

      expect(error).toBeInstanceOf(HostedAppError);
      expect(error.code).toBe("LIMITS_UNAVAILABLE");
      expect(api.post).not.toHaveBeenCalled();
    });

    it.each([
      ["FEATURE_DISABLED", 403, FeatureDisabledError],
      ["ACCOUNT_NOT_SUPPORTED", 403, AccountNotSupportedError],
      ["AUTHENTICATION_REQUIRED", 401, AuthenticationRequiredError],
    ])(
      "with create:false skips the local check and maps the start's %s",
      async (code, status, kind) => {
        api.get.mockResolvedValueOnce(UNAVAILABLE as never).mockResolvedValueOnce(app as never);
        api.post.mockRejectedValueOnce(hostedFailure(code, status));

        await expect(service.startVersion("app-1", zip(900 * MIB))).rejects.toBeInstanceOf(kind);

        expect(api.post).toHaveBeenCalledTimes(1);
      },
    );

    it("sends nothing for a malformed idempotency key", async () => {
      await expect(
        service.startVersion("app-1", zip(5), { idempotency_key: "short" }),
      ).rejects.toBeInstanceOf(InvalidRequestError);

      expect(api.get).not.toHaveBeenCalled();
    });
  });

  describe("uploadVersion", () => {
    const sha = (bytes: Buffer) => createHash("sha256").update(bytes).digest("hex");

    it("starts, transfers and completes a Buffer with fresh keys and the latest etags", async () => {
      const bytes = Buffer.from("<html></html>");
      api.get.mockResolvedValueOnce(AVAILABLE as never).mockResolvedValueOnce(app as never);
      api.post.mockResolvedValueOnce(started as never).mockResolvedValueOnce(queued as never);
      api.put.mockResolvedValueOnce(receipt as never);

      const result = await service.uploadVersion("app-1", {
        source: bytes,
        filename: "index.html",
      });

      expect(result).toEqual({ ...queued, version_id: "ver-1" });
      const [startCall, completeCall] = requested("post");
      expect(startCall[0]).toBe(`${BASE}/app-1/versions`);
      expect(startCall[1]).toEqual({
        filename: "index.html",
        artifact_kind: "html",
        byte_size: bytes.length,
        sha256: sha(bytes),
        routing_mode: "static",
      });
      const startHeaders = startCall[3] as Record<string, string>;
      expect(startHeaders["If-Match"]).toBe("app-etag-3");

      const [putPath, putBody, , putHeaders] = requested("put")[0] as [
        string,
        unknown,
        unknown,
        Record<string, string>,
      ];
      expect(putPath).toBe(`${BASE}/app-1/versions/ver-1/artifact`);
      expect(putBody).toBe(bytes);
      expect(putHeaders).toMatchObject({
        "If-Match": "upload-etag-1",
        "X-Upload-Generation": "2",
        "Content-Type": "application/octet-stream",
      });
      expect(putHeaders["Idempotency-Key"]).toBeUndefined();

      expect(completeCall[0]).toBe(`${BASE}/app-1/versions/ver-1/complete`);
      expect(completeCall[1]).toEqual({ upload_id: "up-1", sha256: sha(bytes), generation: 2 });
      const completeHeaders = completeCall[3] as Record<string, string>;
      expect(completeHeaders["If-Match"]).toBe("version-etag-2");
      expect(completeHeaders["Idempotency-Key"]).not.toBe(startHeaders["Idempotency-Key"]);
      // Complete never self-reads: only the capabilities and the app were read.
      expect(requested("get")).toHaveLength(2);
    });

    it("reads a file path twice as a stream and takes the name from the path", async () => {
      const bytes = Buffer.from("zip bytes");
      const file = join(dir, "site.zip");
      writeFileSync(file, bytes);
      api.get.mockResolvedValueOnce(AVAILABLE as never);
      api.post.mockResolvedValueOnce(started as never).mockResolvedValueOnce(queued as never);
      api.put.mockResolvedValueOnce(receipt as never);

      await service.uploadVersion(
        "app-1",
        { source: file, routing_mode: "spa_history", site_root_hint: "dist" },
        { if_match: "caller-etag" },
      );

      expect(requested("post")[0][1]).toEqual({
        filename: "site.zip",
        artifact_kind: "zip",
        byte_size: bytes.length,
        sha256: sha(bytes),
        routing_mode: "spa_history",
        site_root_hint: "dist",
      });
      expect((requested("post")[0][3] as Record<string, string>)["If-Match"]).toBe("caller-etag");
      const body = requested("put")[0][1] as NodeJS.ReadableStream;
      expect(typeof body.pipe).toBe("function");
      body.on("error", () => undefined);
      body.resume();
    });

    it("sends the caller's idempotency key and if_match on the start, so a retry replays it", async () => {
      const key = "upload-key-0000000000001";
      const options: HostedWriteOptions = { idempotency_key: key, if_match: "app-etag-3" };
      api.get.mockResolvedValueOnce(AVAILABLE as never);
      api.post.mockResolvedValueOnce(started as never).mockResolvedValueOnce(queued as never);
      api.put.mockResolvedValueOnce(receipt as never);

      await service.uploadVersion("app-1", { source: Buffer.from("x"), filename: "a.html" }, options);

      const [startCall, completeCall] = requested("post");
      expect(startCall[3]).toMatchObject({ "Idempotency-Key": key, "If-Match": "app-etag-3" });
      expect((completeCall[3] as Record<string, string>)["Idempotency-Key"]).not.toBe(key);
      // With the caller's If-Match the app is not read: only the capabilities were.
      expect(requested("get")).toHaveLength(1);
    });

    it("refuses a caller's key without if_match before reading the file", async () => {
      const error = await service
        .uploadVersion(
          "app-1",
          { source: join(dir, "missing.html") },
          { idempotency_key: "upload-key-0000000000001" },
        )
        .catch((err) => err);

      expect(error).toBeInstanceOf(InvalidRequestError);
      expect(error.message).toMatch(/idempotency_key needs if_match/);
      expect(api.get).not.toHaveBeenCalled();
    });

    it("requires a filename for a Buffer and sends nothing", async () => {
      await expect(
        service.uploadVersion("app-1", { source: Buffer.from("x") }),
      ).rejects.toBeInstanceOf(InvalidRequestError);

      expect(api.get).not.toHaveBeenCalled();
    });

    it("gives a PUT failure uploadHandle step transfer with the version re-read, and never cancels", async () => {
      // The platform moved the etags when it accepted the transfer, before the bytes failed.
      const moved = {
        ...versionOf("uploading"),
        etag: "version-etag-5",
        upload: { etag: "upload-etag-5", generation: 2 },
      };
      api.get
        .mockResolvedValueOnce(AVAILABLE as never)
        .mockResolvedValueOnce(app as never)
        .mockResolvedValueOnce(moved as never);
      api.post.mockResolvedValueOnce(started as never);
      api.put.mockRejectedValueOnce(noAnswer());

      const error = await service
        .uploadVersion("app-1", { source: Buffer.from("x"), filename: "a.html" })
        .catch((err) => err);

      expect(error).toBeInstanceOf(HostedAppError);
      expect(error.uploadHandle).toEqual({
        step: "transfer",
        version_id: "ver-1",
        upload_id: "up-1",
        generation: 2,
        version_etag: "version-etag-5",
        upload_etag: "upload-etag-5",
        sha256: sha(Buffer.from("x")),
      });
      expect(requested("get")[2][0]).toBe(`${BASE}/app-1/versions/ver-1`);
      expect(api.post).toHaveBeenCalledTimes(1);
    });

    it("keeps the start's etags in the handle when the re-read fails too", async () => {
      api.get
        .mockResolvedValueOnce(AVAILABLE as never)
        .mockResolvedValueOnce(app as never)
        .mockRejectedValueOnce(noAnswer());
      api.post.mockResolvedValueOnce(started as never);
      api.put.mockRejectedValueOnce(
        hostedFailure("STORAGE_UNAVAILABLE", 503, { headers: { "retry-after": "5" } }),
      );

      const error = await service
        .uploadVersion("app-1", { source: Buffer.from("x"), filename: "a.html" })
        .catch((err) => err);

      expect(error).toBeInstanceOf(ServiceBusyError);
      expect(error.uploadHandle).toMatchObject({
        version_etag: "version-etag-1",
        upload_etag: "upload-etag-1",
        generation: 2,
      });
    });

    it("gives a complete failure uploadHandle step complete with the receipt etags", async () => {
      api.get.mockResolvedValueOnce(AVAILABLE as never).mockResolvedValueOnce(app as never);
      api.post
        .mockResolvedValueOnce(started as never)
        .mockRejectedValueOnce(hostedFailure("REVISION_CONFLICT", 409));
      api.put.mockResolvedValueOnce(receipt as never);

      const error = await service
        .uploadVersion("app-1", { source: Buffer.from("x"), filename: "a.html" })
        .catch((err) => err);

      expect(error.uploadHandle).toMatchObject({
        step: "complete",
        version_etag: "version-etag-2",
        upload_etag: "upload-etag-2",
      });
      expect(api.post).toHaveBeenCalledTimes(2);
    });

    it("wraps a failure that is not a hosted error with its cause", async () => {
      const cause = new Error("disk gone");
      api.get.mockResolvedValueOnce(AVAILABLE as never).mockResolvedValueOnce(app as never);
      api.post.mockResolvedValueOnce(started as never);
      api.put.mockRejectedValueOnce(cause);

      const error = await service
        .uploadVersion("app-1", { source: Buffer.from("x"), filename: "a.html" })
        .catch((err) => err);

      expect(error).toBeInstanceOf(HostedAppError);
      expect(error.cause).toBe(cause);
      expect(error.uploadHandle.step).toBe("transfer");
    });

    it("leaves an error at start without an uploadHandle", async () => {
      api.get.mockResolvedValueOnce(AVAILABLE as never).mockResolvedValueOnce(app as never);
      api.post.mockRejectedValueOnce(hostedFailure("QUOTA_EXCEEDED", 409));

      const error = await service
        .uploadVersion("app-1", { source: Buffer.from("x"), filename: "a.html" })
        .catch((err) => err);

      expect(error.code).toBe("QUOTA_EXCEEDED");
      expect(error.uploadHandle).toBeUndefined();
    });
  });

  describe("a retry with the caller's key", () => {
    const KEY = "retry-key-000000000000001";
    const zip = { filename: "site.zip", artifact_kind: "zip" as const, byte_size: 5 };

    // The platform's replay rule: a key replays the first answer only when it comes with the same If-Match.
    // The first answer is lost on the way back, although the platform kept the start.
    function platform() {
      const seen = new Map<string, string | undefined>();
      return (_path: string, _body: unknown, _config: unknown, headers: Record<string, string>) => {
        const key = headers["Idempotency-Key"];
        if (seen.has(key) && seen.get(key) !== headers["If-Match"]) {
          return Promise.reject(hostedFailure("IDEMPOTENCY_CONFLICT", 409));
        }
        const first = !seen.has(key);
        seen.set(key, headers["If-Match"]);
        return first ? Promise.reject(noAnswer()) : Promise.resolve(started);
      };
    }

    it("replays a lost start when the key comes with the same if_match", async () => {
      api.get.mockResolvedValue(AVAILABLE as never);
      api.post.mockImplementation(platform() as never);
      const options = { idempotency_key: KEY, if_match: "app-etag-3" };

      const lost = await service.startVersion("app-1", zip, options).catch((err) => err);
      const replayed = await service.startVersion("app-1", zip, options);

      expect(lost).toBeInstanceOf(HostedAppError);
      expect(lost).toMatchObject({ idempotencyKey: KEY, ifMatch: "app-etag-3" });
      expect(replayed).toEqual(started);
    });

    it("gets a conflict when the repeat carries a newer revision, as a key-only retry would", async () => {
      api.get.mockResolvedValue(AVAILABLE as never);
      api.post.mockImplementation(platform() as never);

      await service.startVersion("app-1", zip, { idempotency_key: KEY, if_match: "app-etag-3" }).catch(() => undefined);
      const error = await service
        .startVersion("app-1", zip, { idempotency_key: KEY, if_match: "app-etag-4" })
        .catch((err) => err);

      expect(error).toBeInstanceOf(IdempotencyConflictError);
    });

    it.each<[string, (s: HostedApplicationService, o: HostedWriteOptions) => Promise<unknown>]>([
      ["startVersion", (s, o) => s.startVersion("app-1", zip, o)],
      ["updateApplication", (s, o) => s.updateApplication("app-1", { name: "x" }, o)],
      ["deleteApplication", (s, o) => s.deleteApplication("app-1", o)],
      ["activate", (s, o) => s.activate("app-1", { version_id: "ver-1" }, o)],
      [
        "completeVersion",
        (s, o) => s.completeVersion("app-1", "ver-1", { upload_id: "up-1", sha256: "x", generation: 2 }, o),
      ],
      [
        "configureVersion",
        (s, o) =>
          s.configureVersion(
            "app-1",
            "ver-1",
            {
              site_root: "dist",
              entrypoint_path: "index.html",
              routing_mode: "static",
              candidate_manifest_digest: "d",
              configuration_revision: 1,
            },
            o,
          ),
      ],
      ["cancelVersion", (s, o) => s.cancelVersion("app-1", "ver-1", o)],
      ["retryVersion", (s, o) => s.retryVersion("app-1", "ver-1", o)],
      ["resetUpload", (s, o) => s.resetUpload("app-1", "ver-1", {}, o)],
    ])("%s refuses a key without if_match and sends nothing", async (_name, call) => {
      const error = await call(service, { idempotency_key: KEY }).catch((err: unknown) => err);

      expect(error).toBeInstanceOf(InvalidRequestError);
      expect((error as InvalidRequestError).code).toBe("INVALID_REQUEST");
      expect(api.get).not.toHaveBeenCalled();
      expect(api.post).not.toHaveBeenCalled();
      expect(api.patch).not.toHaveBeenCalled();
      expect(api.put).not.toHaveBeenCalled();
      expect(api.delete).not.toHaveBeenCalled();
    });

    it("lets createApplication take a key alone, as it reads no revision", async () => {
      api.post.mockResolvedValueOnce(app as never);

      await service.createApplication({ name: "a", description: "b", project: "p" }, { idempotency_key: KEY });

      expect((requested("post")[0][3] as Record<string, string>)["Idempotency-Key"]).toBe(KEY);
    });
  });

  describe("waitForValidation", () => {
    const report = {
      state: "awaiting_configuration",
      roots: ["dist"],
      entries: ["dist/index.html"],
      warnings: [],
      errors: [],
      file_count: 2,
      expanded_bytes: 10,
      candidate_manifest_digest: "digest-1",
      configuration_revision: 4,
    };

    beforeEach(() => {
      jest.useFakeTimers();
    });

    const settle = async <T>(promise: Promise<T>, ms: number): Promise<T> => {
      const guarded = promise.then(
        (value) => ({ value }),
        (error) => ({ error }),
      );
      await jest.advanceTimersByTimeAsync(ms);
      const outcome = (await guarded) as { value?: T; error?: unknown };
      if ("error" in outcome) throw outcome.error;
      return outcome.value as T;
    };

    it("exposes the retryable codes of the backend", () => {
      expect([...RETRYABLE_VALIDATION_CODES].sort()).toEqual(
        [
          "CONTENT_UNAVAILABLE",
          "SERVICE_BUSY",
          "STORAGE_IMMUTABLE",
          "STORAGE_LIMIT",
          "STORAGE_UNAVAILABLE",
          "UPLOAD_SIZE_MISMATCH",
          "VALIDATION_UNAVAILABLE",
          "WRITER_ACTIVE",
        ].sort(),
      );
    });

    it("polls queued then a retryable failure and returns the report of awaiting_configuration", async () => {
      api.get
        .mockResolvedValueOnce(versionOf("queued") as never)
        .mockResolvedValueOnce(
          versionOf("failed", { error_code: "VALIDATION_UNAVAILABLE", retry_count: 1 }) as never,
        )
        .mockResolvedValueOnce(versionOf("awaiting_configuration") as never)
        .mockResolvedValueOnce(report as never);

      const outcome = await settle(
        service.waitForValidation("app-1", "ver-1", { interval: 5 }),
        20_000,
      );

      expect(outcome.version.validation_state).toBe("awaiting_configuration");
      expect(outcome.report).toMatchObject({
        roots: ["dist"],
        entries: ["dist/index.html"],
        candidate_manifest_digest: "digest-1",
        configuration_revision: 4,
      });
      const paths = requested("get").map((call) => call[0]);
      expect(paths).toEqual([
        `${BASE}/app-1/versions/ver-1`,
        `${BASE}/app-1/versions/ver-1`,
        `${BASE}/app-1/versions/ver-1`,
        `${BASE}/app-1/versions/ver-1/validation`,
      ]);
    });

    it("gives each poll a request timeout of at most 30 seconds", async () => {
      api.get.mockResolvedValueOnce(versionOf("accepted") as never);

      await service.waitForValidation("app-1", "ver-1", { timeout: 10 });
      api.get.mockResolvedValueOnce(versionOf("accepted") as never);
      await service.waitForValidation("app-1", "ver-1", { timeout: 600 });

      expect((requested("get")[0][2] as { timeout: number }).timeout).toBe(10_000);
      expect((requested("get")[1][2] as { timeout: number }).timeout).toBe(30_000);
    });

    it("returns a failed version at retry_count 3 with its report", async () => {
      api.get
        .mockResolvedValueOnce(
          versionOf("failed", { error_code: "VALIDATION_UNAVAILABLE", retry_count: 3 }) as never,
        )
        .mockResolvedValueOnce({ ...report, state: "failed" } as never);

      const outcome = await service.waitForValidation("app-1", "ver-1");

      expect(outcome.version.validation_state).toBe("failed");
      expect(outcome.report?.state).toBe("failed");
    });

    it("returns a failed version with a non-retryable code at once", async () => {
      api.get
        .mockResolvedValueOnce(versionOf("failed", { error_code: "ARCHIVE_INVALID" }) as never)
        .mockResolvedValueOnce(report as never);

      const outcome = await service.waitForValidation("app-1", "ver-1");

      expect(outcome.version.validation_state).toBe("failed");
      expect(requested("get")).toHaveLength(2);
    });

    it("returns an accepted version without a report", async () => {
      api.get.mockResolvedValueOnce(versionOf("accepted") as never);

      const outcome = await service.waitForValidation("app-1", "ver-1");

      expect(outcome.report).toBeUndefined();
      expect(requested("get")).toHaveLength(1);
    });

    it("continues after a 503 on one poll, waiting at least its retry-after", async () => {
      api.get
        .mockRejectedValueOnce(hostedFailure("STORAGE_UNAVAILABLE", 503, { headers: { "retry-after": "12" } }))
        .mockResolvedValueOnce(versionOf("accepted") as never);

      const waiting = service.waitForValidation("app-1", "ver-1", { interval: 5 });
      const done = waiting.then(() => true);
      await jest.advanceTimersByTimeAsync(11_000);
      expect(api.get).toHaveBeenCalledTimes(1);
      await jest.advanceTimersByTimeAsync(1_000);
      expect(await done).toBe(true);
      expect(api.get).toHaveBeenCalledTimes(2);
    });

    it.each(["SOMETHING", "STORAGE_UNAVAILABLE"])("stops at once on a 503 %s without Retry-After", async (code) => {
      api.get.mockRejectedValueOnce(hostedFailure(code, 503));

      const err = await service.waitForValidation("app-1", "ver-1", { interval: 5 }).catch((e) => e);

      expect(err).toBeInstanceOf(ServiceUnavailableError);
      expect(api.get).toHaveBeenCalledTimes(1);
    });

    it("repeats a poll that got no answer, a 502 or a 504, then returns", async () => {
      api.get
        .mockRejectedValueOnce(noAnswer("ETIMEDOUT"))
        .mockRejectedValueOnce(hostedFailure("BAD_GATEWAY", 502))
        .mockRejectedValueOnce(hostedFailure("GATEWAY_TIMEOUT", 504))
        .mockResolvedValueOnce(versionOf("accepted") as never);

      const outcome = await settle(
        service.waitForValidation("app-1", "ver-1", { interval: 5 }),
        20_000,
      );

      expect(outcome.version.validation_state).toBe("accepted");
      expect(api.get).toHaveBeenCalledTimes(4);
    });

    it("reads the report inside the wait: capped, and repeated when it fails in passing", async () => {
      api.get
        .mockResolvedValueOnce(versionOf("awaiting_configuration") as never)
        .mockRejectedValueOnce(noAnswer())
        .mockResolvedValueOnce(versionOf("awaiting_configuration") as never)
        .mockResolvedValueOnce(report as never);

      const outcome = await settle(
        service.waitForValidation("app-1", "ver-1", { timeout: 600, interval: 5 }),
        10_000,
      );

      expect(outcome.report).toMatchObject({ configuration_revision: 4 });
      const reportCall = requested("get")[3];
      expect(reportCall[0]).toBe(`${BASE}/app-1/versions/ver-1/validation`);
      expect((reportCall[2] as { timeout: number }).timeout).toBe(30_000);
    });

    it("does not repeat a 500 the server answered", async () => {
      api.get.mockRejectedValueOnce(hostedFailure("INTERNAL_ERROR", 500));

      await expect(service.waitForValidation("app-1", "ver-1")).rejects.toMatchObject({
        statusCode: 500,
      });
      expect(api.get).toHaveBeenCalledTimes(1);
    });

    it("raises ValidationTimeoutError with the last failure as cause when the reads keep failing", async () => {
      const last = noAnswer("ECONNRESET");
      api.get.mockRejectedValueOnce(noAnswer("ETIMEDOUT")).mockRejectedValue(last);

      const error = await settle(
        service.waitForValidation("app-1", "ver-1", { timeout: 12, interval: 5 }),
        30_000,
      ).catch((err) => err);

      expect(error).toBeInstanceOf(ValidationTimeoutError);
      expect((error.cause as HostedAppError).cause).toBe(last);
    });

    it("propagates a 404", async () => {
      api.get.mockRejectedValueOnce(hostedNotFound(`${BASE}/app-1/versions/ver-1`, "not found"));

      await expect(service.waitForValidation("app-1", "ver-1")).rejects.toBeInstanceOf(
        HostedAppNotFoundError,
      );
    });

    it("raises ValidationTimeoutError once the timeout has passed", async () => {
      api.get.mockResolvedValue(versionOf("validating") as never);

      const error = await settle(
        service.waitForValidation("app-1", "ver-1", { timeout: 12, interval: 5 }),
        30_000,
      ).catch((err) => err);

      expect(error).toBeInstanceOf(ValidationTimeoutError);
      expect(api.get).toHaveBeenCalledTimes(3);
    });
  });
});
