import { afterEach, beforeEach, describe, expect, it, jest } from "@jest/globals";
import { Readable } from "node:stream";
import { ApiError, NotFoundError } from "../../../src/exceptions/exceptions";
import {
  AccountNotSupportedError,
  HostedAppNotFoundError,
  NoLiveVersionError,
  NotManagerError,
  ServiceBusyError,
  VersionNotDownloadableError,
} from "../../../src/exceptions/hosted";
import type {
  HostedApplication,
  HostedApplicationVersion,
} from "../../../src/models/hosted_application";
import { HostedApplicationService } from "../../../src/services/hosted_application";
import { parseContentDisposition } from "../../../src/utils/hosted";
import { ApiRequestHandler } from "../../../src/utils/http";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

const BASE = "/v1/hosted-applications";

const managed: HostedApplication = {
  id: "app-1",
  name: "Demo",
  shared: false,
  is_global: false,
  categories: [],
  user_abilities: ["read", "write"],
  can_share: true,
  can_moderate: false,
  suspended: false,
  has_active_version: true,
  active_version_id: "ver-live",
  has_cover: false,
  revision: 3,
  etag: "app-etag-3",
};

const goodVersion: HostedApplicationVersion = {
  id: "ver-1",
  sequence: 1,
  validation_state: "passed",
  can_preview: true,
  can_activate: true,
  requested_configuration: {},
  etag: "version-etag",
  can_download: true,
};

function notFound(): NotFoundError {
  return new NotFoundError("Resource", `${BASE}/app-1/original`, {
    message: "Not found",
    response: { error: { message: "Not found", details: { code: "NOT_FOUND" } } },
  });
}

function coded(code: string, status: number, headers: Record<string, string> = {}): ApiError {
  const retry = headers["retry-after"] ? Number(headers["retry-after"]) : undefined;
  return new ApiError(
    `raw ${code}`,
    status,
    { error: { message: `backend says ${code}`, details: { code } } },
    undefined,
    undefined,
    headers,
    retry,
  );
}

function reply(headers: Record<string, string>, stream: Readable = Readable.from(["x"])) {
  return { stream, status: 200, headers };
}

describe("parseContentDisposition", () => {
  it.each([
    ["attachment; filename=\"site.zip\"; filename*=UTF-8''site.zip", "site.zip"],
    ["attachment; filename=\"fallback.html\"; filename*=UTF-8''%D0%B4%D0%BE%D0%BC.html", "дом.html"],
    ["attachment; filename=\"a.html\"", "a.html"],
    ["attachment; filename=plain.zip", "plain.zip"],
    ['attachment; filename="we\\"ird.zip"', 'we"ird.zip'],
    ["attachment; filename*=UTF-8''..%2F..%2Fetc%2Fpasswd", "passwd"],
    ['attachment; filename="..\\..\\win\\evil.exe"', "evil.exe"],
    ["attachment; filename*=UTF-8'en'%E0%A4%A.zip; filename=\"ok.zip\"", "ok.zip"],
  ])("reads %s", (header, expected) => {
    expect(parseContentDisposition(header)).toBe(expected);
  });

  it.each([
    undefined,
    "",
    "attachment",
    "attachment; filename*=UTF-8''",
    "attachment; filename*=UTF-8''.",
    "attachment; filename*=UTF-8''..",
    "attachment; filename*=UTF-8''%2E%2E",
    "attachment; filename*=UTF-8''dir%2F",
    'attachment; filename=".."',
  ])("gives null for %s", (header) => {
    expect(parseContentDisposition(header)).toBeNull();
  });
});

describe("HostedApplicationService.downloadOriginal", () => {
  let api: jest.Mocked<ApiRequestHandler>;
  let service: HostedApplicationService;
  const getMock = () => api.get as unknown as jest.Mock<(...args: any[]) => Promise<any>>;
  const streamMock = () =>
    api.getStream as unknown as jest.Mock<(...args: any[]) => Promise<any>>;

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
      { apiDomain: "https://your-codemie-host.example.com", token: "t" },
      { clientMarker: "codemie-cli/0.1.0" },
    );
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  describe("result", () => {
    it("reads the file name, type and length from the headers and sends no key or marker", async () => {
      const stream = Readable.from(["abc"]);
      streamMock().mockResolvedValue(
        reply(
          {
            "content-type": "application/zip",
            "content-disposition": "attachment; filename=\"a.zip\"; filename*=UTF-8''a%20b.zip",
            "content-length": "3",
          },
          stream,
        ),
      );

      const download = await service.downloadOriginal("app 1", "ver/1");

      expect(download.filename).toBe("a b.zip");
      expect(download.content_type).toBe("application/zip");
      expect(download.content_length).toBe(3);
      const chunks: Buffer[] = [];
      for await (const chunk of download.stream) chunks.push(Buffer.from(chunk));
      expect(Buffer.concat(chunks).toString()).toBe("abc");
      const [path, options] = streamMock().mock.calls[0] as [string, Record<string, unknown>];
      expect(path).toBe(`${BASE}/app%201/versions/ver%2F1/original`);
      expect(JSON.stringify(options.headers ?? {})).not.toMatch(/idempotency|x-codemie-client/i);
      expect(options.timeout).toBe(10_000);
    });

    it("uses the live route without a version and leaves a bad length undefined", async () => {
      streamMock().mockResolvedValue(
        reply({ "content-type": "text/html", "content-length": "-4" }),
      );

      const download = await service.downloadOriginal("app-1");

      expect(streamMock().mock.calls[0][0]).toBe(`${BASE}/app-1/original`);
      expect(download.content_length).toBeUndefined();
      expect(download.filename).toBeNull();
    });

    it("honours connect_timeout as the response timeout", async () => {
      streamMock().mockResolvedValue(reply({ "content-type": "text/html" }));
      await service.downloadOriginal("app-1", undefined, { connect_timeout: 3 });
      expect(streamMock().mock.calls[0][1].timeout).toBe(3000);
    });
  });

  describe("idle protection", () => {
    it("destroys a stream that gets no bytes for idle_timeout", async () => {
      jest.useFakeTimers({ doNotFake: ["nextTick", "setImmediate"] });
      const source = new Readable({ read() {} });
      streamMock().mockResolvedValue(reply({ "content-type": "text/html" }, source));
      const download = await service.downloadOriginal("app-1", undefined, { idle_timeout: 2 });
      const errors: Error[] = [];
      download.stream.on("error", (err) => errors.push(err));

      jest.advanceTimersByTime(2000);

      await new Promise((resolve) => setImmediate(resolve));

      expect(download.stream.destroyed).toBe(true);
      expect(source.destroyed).toBe(true);
      expect(errors).toHaveLength(1);
      expect(errors[0].message).toMatch(/idle/i);
    });

    it("lets a stream that keeps delivering live on", async () => {
      jest.useFakeTimers({ doNotFake: ["nextTick", "setImmediate"] });
      const source = new Readable({ read() {} });
      streamMock().mockResolvedValue(reply({ "content-type": "text/html" }, source));
      const download = await service.downloadOriginal("app-1", undefined, { idle_timeout: 2 });
      download.stream.on("data", () => {});

      for (let i = 0; i < 3; i++) {
        jest.advanceTimersByTime(1500);
        source.push("chunk");
        await new Promise((resolve) => setImmediate(resolve));
      }

      expect(download.stream.destroyed).toBe(false);
      source.push(null);
    });

    it("arms the idle timeout on the response itself when it has one", async () => {
      const source = Object.assign(new Readable({ read() {} }), { setTimeout: jest.fn() });
      streamMock().mockResolvedValue(reply({ "content-type": "text/html" }, source));

      const download = await service.downloadOriginal("app-1", undefined, { idle_timeout: 7 });

      expect(download.stream).toBe(source);
      expect(source.setTimeout).toHaveBeenCalledWith(7000, expect.any(Function));
      const fire = (source.setTimeout as jest.Mock).mock.calls[0][1] as () => void;
      source.on("error", () => {});
      fire();
      expect(source.destroyed).toBe(true);
    });

    it("destroys the returned stream when the source errors", async () => {
      const source = new Readable({ read() {} });
      streamMock().mockResolvedValue(reply({ "content-type": "text/html" }, source));
      const download = await service.downloadOriginal("app-1");
      const errors: Error[] = [];
      download.stream.on("error", (err) => errors.push(err));

      source.destroy(new Error("socket reset"));
      await new Promise((resolve) => setImmediate(resolve));

      expect(download.stream.destroyed).toBe(true);
      expect(errors[0].message).toBe("socket reset");
    });

    it("destroys the source when the caller destroys the returned stream", async () => {
      const source = new Readable({ read() {} });
      streamMock().mockResolvedValue(reply({ "content-type": "text/html" }, source));
      const download = await service.downloadOriginal("app-1");

      download.stream.destroy();
      await new Promise((resolve) => setImmediate(resolve));

      expect(source.destroyed).toBe(true);
    });
  });

  describe("coded refusals", () => {
    it("maps a busy download to ServiceBusyError with the retry delay", async () => {
      streamMock().mockRejectedValue(coded("DOWNLOADS_BUSY", 503, { "retry-after": "5" }));
      const err = await service.downloadOriginal("app-1").catch((e) => e);
      expect(err).toBeInstanceOf(ServiceBusyError);
      expect(err.retryAfter).toBe(5);
    });

    it("maps a refused account to AccountNotSupportedError", async () => {
      streamMock().mockRejectedValue(coded("ACCOUNT_NOT_SUPPORTED", 403));
      await expect(service.downloadOriginal("app-1")).rejects.toBeInstanceOf(
        AccountNotSupportedError,
      );
      expect(getMock()).not.toHaveBeenCalled();
    });
  });

  describe("404 classifier", () => {
    const original = notFound();
    beforeEach(() => {
      streamMock().mockRejectedValue(original);
    });

    it("names an application that cannot be read", async () => {
      getMock().mockRejectedValue(notFound());
      const err = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(err).toBeInstanceOf(HostedAppNotFoundError);
      expect(err).not.toBeInstanceOf(NotManagerError);
      expect(getMock()).toHaveBeenCalledTimes(1);
    });

    it("names a caller whose abilities lack write as not a manager", async () => {
      getMock().mockResolvedValue({ ...managed, user_abilities: ["read"] });
      const err = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(err).toBeInstanceOf(NotManagerError);
      expect(err.statusCode).toBe(404);
      expect(err.cause).toBe(original);
      expect(getMock()).toHaveBeenCalledTimes(1);
    });

    it("classifies a writer further even when the app read has no etag", async () => {
      getMock()
        .mockResolvedValueOnce({ ...managed, etag: undefined })
        .mockResolvedValueOnce(goodVersion);
      const err = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(err).toBeInstanceOf(HostedAppNotFoundError);
      expect(err).not.toBeInstanceOf(NotManagerError);
      expect(getMock()).toHaveBeenCalledTimes(2);
    });

    it("carries the 404's body, request and retry delay onto the classified error", async () => {
      const body = { error: { message: "Not found", details: { code: "NOT_FOUND" } } };
      const request = { method: "GET", path: `${BASE}/app-1/original` };
      streamMock().mockRejectedValue(
        new NotFoundError("Resource", `${BASE}/app-1/original`, {
          message: "Not found",
          response: body,
          body,
          request,
          headers: { "retry-after": "7" },
          retryAfter: 7,
        }),
      );
      getMock().mockRejectedValue(notFound());
      const err = await service.downloadOriginal("app-1").catch((e) => e);
      expect(err).toBeInstanceOf(HostedAppNotFoundError);
      expect(err.retryAfter).toBe(7);
      expect(err.body).toEqual(body);
      expect(err.request).toEqual(request);
      expect(err.headers).toEqual({ "retry-after": "7" });
    });

    it("names a missing live version", async () => {
      getMock().mockResolvedValue({ ...managed, has_active_version: false, active_version_id: undefined });
      const err = await service.downloadOriginal("app-1").catch((e) => e);
      expect(err).toBeInstanceOf(NoLiveVersionError);
      expect(err.cause).toBe(original);
      expect(getMock()).toHaveBeenCalledTimes(1);
    });

    it.each([
      ["failed", { validation_state: "failed" }],
      ["canceled", { validation_state: "canceled" }],
      ["rejected", { validation_state: "rejected" }],
      ["blocked", { security_state: "blocked" }],
      ["can_download false", { can_download: false }],
    ])("names a version that is not downloadable (%s)", async (_name, patch) => {
      getMock().mockResolvedValueOnce(managed).mockResolvedValueOnce({ ...goodVersion, ...patch });
      const err = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(err).toBeInstanceOf(VersionNotDownloadableError);
      expect(err.cause).toBe(original);
      expect(getMock()).toHaveBeenCalledTimes(2);
      expect(getMock().mock.calls[1][0]).toBe(`${BASE}/app-1/versions/ver-1`);
    });

    it("checks the active version on the live route", async () => {
      getMock()
        .mockResolvedValueOnce(managed)
        .mockResolvedValueOnce({ ...goodVersion, can_download: false });
      await expect(service.downloadOriginal("app-1")).rejects.toBeInstanceOf(
        VersionNotDownloadableError,
      );
      expect(getMock().mock.calls[1][0]).toBe(`${BASE}/app-1/versions/ver-live`);
    });

    it("falls back to the plain 404 with the download error as cause when nothing matches", async () => {
      getMock().mockResolvedValueOnce(managed).mockResolvedValueOnce(goodVersion);
      const err = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(err).toBeInstanceOf(HostedAppNotFoundError);
      expect(err.cause).toBe(original);
      expect(err.statusCode).toBe(404);
    });

    it("keeps the download 404 as cause when a lookup fails", async () => {
      getMock().mockResolvedValueOnce(managed).mockRejectedValueOnce(coded("STORAGE_UNAVAILABLE", 503));
      const err = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(err).toBeInstanceOf(HostedAppNotFoundError);
      expect(err.cause).toBe(original);
    });
  });
});
