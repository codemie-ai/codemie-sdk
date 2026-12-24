import { createServer } from "node:http";
import type { IncomingMessage, Server, ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import type { Readable } from "node:stream";
import { afterAll, beforeAll, describe, expect, it, jest } from "@jest/globals";
import { ApiError, NotFoundError } from "../../../src/exceptions";
import { ServiceBusyError, toHostedError } from "../../../src/exceptions/hosted";
import { ApiRequestHandler } from "../../../src/utils/http";

interface Seen {
  method?: string;
  url?: string;
  headers: IncomingMessage["headers"];
  body: Buffer;
}

let server: Server;
let handler: ApiRequestHandler;
let seen: Seen;

function route(req: IncomingMessage, res: ServerResponse): void {
  const chunks: Buffer[] = [];
  req.on("data", (c: Buffer) => chunks.push(c));
  req.on("end", () => {
    seen = { method: req.method, url: req.url, headers: req.headers, body: Buffer.concat(chunks) };
    const url = req.url ?? "";
    if (url.startsWith("/ok")) {
      res.writeHead(200, { "Content-Type": "application/json", "X-Custom": "abc", ETag: '"v1"' });
      res.end(JSON.stringify({ ok: true }));
    } else if (url.startsWith("/busy")) {
      res.writeHead(503, { "Content-Type": "application/json", "Retry-After": "5" });
      res.end(JSON.stringify({ error: { message: "busy", details: { code: "DOWNLOADS_BUSY" } } }));
    } else if (url.startsWith("/slow-busy")) {
      // Headers arrive only after a delay, as a busy download slot does.
      setTimeout(() => {
        res.writeHead(429, { "Content-Type": "application/json", "Retry-After": "5" });
        res.end(JSON.stringify({ error: { message: "busy", details: { code: "DOWNLOADS_BUSY" } } }));
      }, 300);
    } else if (url.startsWith("/missing")) {
      res.writeHead(404, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: { message: "nope", details: { code: "NOT_FOUND" } } }));
    } else if (url.startsWith("/stall")) {
      // Error headers, then a body that never finishes.
      res.writeHead(503, { "Content-Type": "application/json" });
      res.write('{"error":');
    } else if (url.startsWith("/html")) {
      res.writeHead(500, { "Content-Type": "text/html" });
      res.end(`<html>${"x".repeat(100 * 1024)}</html>`);
    } else {
      res.writeHead(204);
      res.end();
    }
  });
}

beforeAll(async () => {
  server = createServer(route);
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as AddressInfo;
  handler = new ApiRequestHandler({ apiDomain: `http://127.0.0.1:${port}`, token: "tok" });
});

afterAll(async () => {
  server.closeAllConnections();
  await new Promise<void>((resolve) => server.close(() => resolve()));
});

describe("ApiRequestHandler raw transport", () => {
  it("sends a body-less DELETE with application/json and extra headers", async () => {
    await handler.delete("/ok", {}, { "Idempotency-Key": "k-1234567890123456" });
    expect(seen.method).toBe("DELETE");
    expect(seen.headers["content-type"]).toBe("application/json");
    expect(seen.headers["idempotency-key"]).toBe("k-1234567890123456");
    expect(seen.headers.authorization).toBe("Bearer tok");
  });

  it("keeps the two-argument delete working", async () => {
    await handler.delete("/ok", { params: { a: "1" } });
    expect(seen.url).toBe("/ok?a=1");
    expect(seen.headers["content-type"]).toBe("application/json");
  });

  it("sends a Buffer PUT body as-is with a caller octet-stream content type", async () => {
    const payload = Buffer.from([0, 1, 2, 3, 255]);
    await handler.put(
      "/ok",
      payload,
      { maxBodyLength: Infinity, maxContentLength: Infinity },
      { "Content-Type": "application/octet-stream", "If-Match": '"v1"' },
    );
    expect(seen.headers["content-type"]).toBe("application/octet-stream");
    expect(seen.headers["if-match"]).toBe('"v1"');
    expect(seen.body.equals(payload)).toBe(true);
  });

  it("getStream returns status, lower-cased headers and an unread stream", async () => {
    const result = await handler.getStream("/ok", { params: { q: "1" }, headers: { "X-Req": "r" } });
    expect(result.status).toBe(200);
    expect(result.headers["x-custom"]).toBe("abc");
    expect(result.headers.etag).toBe('"v1"');
    expect(seen.url).toBe("/ok?q=1");
    expect(seen.headers["x-req"]).toBe("r");
    expect(typeof (result.stream as Readable).pipe).toBe("function");
    const chunks: Buffer[] = [];
    for await (const c of result.stream) chunks.push(Buffer.from(c as Buffer));
    expect(JSON.parse(Buffer.concat(chunks).toString())).toEqual({ ok: true });
  });

  it("reports a delayed 429 DOWNLOADS_BUSY as busy, not as a timeout", async () => {
    const err = await handler.getStream("/slow-busy", { timeout: 5_000 }).catch((e: unknown) => e);
    const mapped = toHostedError(err as ApiError);
    expect(mapped).toBeInstanceOf(ServiceBusyError);
    expect(mapped.code).toBe("DOWNLOADS_BUSY");
    expect(mapped.retryAfter).toBe(5);
  });

  it("exposes Retry-After as retryAfter and the response headers on ApiError", async () => {
    const err = await handler.get("/busy").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    const apiErr = err as ApiError;
    expect(apiErr.statusCode).toBe(503);
    expect(apiErr.retryAfter).toBe(5);
    expect(apiErr.headers?.["retry-after"]).toBe("5");
  });

  it("keeps the error envelope of a streamed 404", async () => {
    const err = await handler.getStream("/missing").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(NotFoundError);
    const nf = err as NotFoundError;
    const envelope = (nf.response as { error: { details: { code: string } } }).error;
    expect(envelope.details.code).toBe("NOT_FOUND");
  });

  it("classifies a streamed 100 KiB HTML 500 by status without a parsed response", async () => {
    const err = (await handler.getStream("/html").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.statusCode).toBe(500);
    expect(err.response).toEqual({});
    expect((err.response as Record<string, unknown>).error).toBeUndefined();
  });

  it("gives up on a stalled streamed error body within the request timeout", async () => {
    const begun = Date.now();
    const err = (await handler
      .getStream("/stall", { timeout: 300 })
      .catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.statusCode).toBe(503);
    expect(Date.now() - begun).toBeLessThan(2000);
  }, 4000);

  it("gives up on a stalled streamed error body of a call without a timeout", async () => {
    jest.useFakeTimers({ doNotFake: ["nextTick", "setImmediate", "queueMicrotask"] });
    try {
      let settled = false;
      const pending = handler
        .stream("/stall")
        .catch((e: unknown) => e)
        .finally(() => {
          settled = true;
        });
      // Real I/O moves on between turns while fake time runs ahead, far past any bound on the read.
      for (let turn = 0; turn < 500 && !settled; turn++) {
        await new Promise((resolve) => setImmediate(resolve));
        jest.advanceTimersByTime(500);
      }

      const err = (await pending) as ApiError;
      expect(err).toBeInstanceOf(ApiError);
      expect(err.statusCode).toBe(503);
    } finally {
      jest.useRealTimers();
    }
  }, 4000);
});
