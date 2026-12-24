import { createServer } from "node:http";
import type { IncomingMessage, Server, ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import { ApiError } from "../../../src/exceptions";
import { WorkflowExecutionService } from "../../../src/services/workflow_execution";
import { ApiRequestHandler } from "../../../src/utils/http";

let server: Server;
let service: WorkflowExecutionService;
let lastRequest: { method?: string; url?: string } = {};

function route(req: IncomingMessage, res: ServerResponse): void {
  req.resume();
  req.on("end", () => {
    lastRequest = { method: req.method, url: req.url };
    const id = (req.url ?? "").split("/executions/")[1]?.split("/")[0];
    if (id === "forbidden") {
      res.writeHead(403, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: { message: "forbidden" } }));
    } else if (id === "conflict") {
      res.writeHead(409, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: { message: "execution is not resumable" } }));
    } else if (id === "unavailable") {
      res.writeHead(503, { "Content-Type": "application/json", "Retry-After": "7" });
      res.end(
        JSON.stringify({
          error: {
            message: "workflow recovery is unavailable",
            help: "Retry the resume later.",
          },
        }),
      );
    } else {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: true }));
    }
  });
}

beforeAll(async () => {
  server = createServer(route);
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as AddressInfo;
  const handler = new ApiRequestHandler({ apiDomain: `http://127.0.0.1:${port}`, token: "tok" });
  service = new WorkflowExecutionService(handler, "wf-1");
});

afterAll(async () => {
  server.closeAllConnections();
  await new Promise<void>((resolve) => server.close(() => resolve()));
});

describe("WorkflowExecutionService.resume errors", () => {
  it.each([
    ["forbidden", 403],
    ["conflict", 409],
  ])("rejects a %s resume with an ApiError carrying status %i", async (id, status) => {
    const err = await service.resume(id).catch((e: unknown) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).statusCode).toBe(status);
    expect((err as ApiError).retryAfter).toBeUndefined();
    expect(lastRequest.method).toBe("PUT");
    expect(lastRequest.url).toContain(`/v1/workflows/wf-1/executions/${id}/resume`);
  });

  it("rejects a 503 resume with statusCode 503 and the backend message, and reads retryAfter when the server sends Retry-After", async () => {
    const err = await service.resume("unavailable").catch((e: unknown) => e);

    expect(err).toBeInstanceOf(ApiError);
    const apiErr = err as ApiError;
    expect(apiErr.statusCode).toBe(503);
    expect(apiErr.retryAfter).toBe(7);
    expect(apiErr.message).toContain("workflow recovery is unavailable");
  });
});
