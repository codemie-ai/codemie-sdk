import { afterEach, beforeEach, describe, expect, it, jest } from "@jest/globals";
import { Readable } from "node:stream";
import {
  AccountNotSupportedError,
  HostedAppNotFoundError,
  NoLiveVersionError,
  OriginalMissingError,
  ServiceBusyError,
  ServiceUnavailableError,
  VersionNotDownloadableError,
} from "../../../src/exceptions/hosted";
import { HostedApplicationService } from "../../../src/services/hosted_application";
import { parseContentDisposition } from "../../../src/utils/hosted";
import { ApiRequestHandler } from "../../../src/utils/http";
import { hostedFailure, hostedNotFound } from "../hosted_fixtures";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

const BASE = "/v1/hosted-applications";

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
      expect(options.timeout).toBe(30_000);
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

    it("waits 30 seconds for the response by default", async () => {
      streamMock().mockResolvedValue(reply({ "content-type": "text/html" }));
      await service.downloadOriginal("app-1");
      expect(streamMock().mock.calls[0][1].timeout).toBe(30_000);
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
      streamMock().mockRejectedValue(hostedFailure("DOWNLOADS_BUSY", 503, { headers: { "retry-after": "5" } }));
      const err = await service.downloadOriginal("app-1").catch((e) => e);
      expect(err).toBeInstanceOf(ServiceBusyError);
      expect(err.retryAfter).toBe(5);
    });

    it("maps a refused account to AccountNotSupportedError", async () => {
      streamMock().mockRejectedValue(hostedFailure("ACCOUNT_NOT_SUPPORTED", 403));
      await expect(service.downloadOriginal("app-1")).rejects.toBeInstanceOf(
        AccountNotSupportedError,
      );
      expect(getMock()).not.toHaveBeenCalled();
    });
  });

  describe("503 refusals", () => {
    it("maps a 503 without Retry-After to ServiceUnavailableError", async () => {
      streamMock().mockRejectedValue(hostedFailure("SOMETHING", 503));
      const err = await service.downloadOriginal("app-1").catch((e) => e);
      expect(err).toBeInstanceOf(ServiceUnavailableError);
      expect(err).not.toBeInstanceOf(ServiceBusyError);
    });

    it("does not report a missing original as not found", async () => {
      streamMock().mockRejectedValue(hostedFailure("ORIGINAL_MISSING", 503));
      const err = await service.downloadOriginal("app-1").catch((e) => e);
      expect(err).toBeInstanceOf(OriginalMissingError);
      expect(err).not.toBeInstanceOf(HostedAppNotFoundError);
      expect(getMock()).not.toHaveBeenCalled();
    });

    it("reports a slow DOWNLOADS_BUSY (429) as busy, not as a timeout", async () => {
      streamMock().mockRejectedValue(hostedFailure("DOWNLOADS_BUSY", 429));
      const err = await service.downloadOriginal("app-1").catch((e) => e);
      expect(err).toBeInstanceOf(ServiceBusyError);
      expect(err.code).toBe("DOWNLOADS_BUSY");
    });
  });

  describe("coded 404 refusals", () => {
    it.each([
      ["NO_LIVE_VERSION", NoLiveVersionError],
      ["VERSION_NOT_DOWNLOADABLE", VersionNotDownloadableError],
    ])("raises the specific class for %s with one request", async (code, cls) => {
      streamMock().mockRejectedValue(hostedFailure(code, 404));
      const err = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(err).toBeInstanceOf(cls);
      expect(err).toBeInstanceOf(HostedAppNotFoundError);
      expect(err.code).toBe(code);
      expect(err.message).toBe(`backend says ${code}`);
      expect(streamMock()).toHaveBeenCalledTimes(1);
      expect(getMock()).not.toHaveBeenCalled();
    });

    it("keeps a plain not-found for an unknown or missing code, without extra reads", async () => {
      streamMock().mockRejectedValueOnce(hostedFailure("SOMETHING_NEW", 404));
      const unknown = await service.downloadOriginal("app-1").catch((e) => e);
      expect(unknown.constructor).toBe(HostedAppNotFoundError);

      streamMock().mockRejectedValueOnce(hostedNotFound(`${BASE}/app-1/original`));
      const bare = await service.downloadOriginal("app-1", "ver-1").catch((e) => e);
      expect(bare.constructor).toBe(HostedAppNotFoundError);
      expect(getMock()).not.toHaveBeenCalled();
      expect(streamMock()).toHaveBeenCalledTimes(2);
    });
  });
});
