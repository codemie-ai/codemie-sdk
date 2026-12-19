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
import { ApiError, NotFoundError } from "../../../src/exceptions";
import { ProjectBudgetError } from "../../../src/models/projectBudget";
import { ProjectBudgetGroupService } from "../../../src/services/projectBudgetGroups";
import { ApiRequestHandler } from "../../../src/utils/http";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));
jest.mock("../../../src/auth/credentials");

const GROUPS = "/v1/admin/project-budget-groups";

/** Await a promise that must reject and hand back the rejection. */
async function caught(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("expected the call to reject");
}

describe("ProjectBudgetGroupService.update", () => {
  const config = { apiDomain: "https://api.example.com", token: "t" };
  let service: ProjectBudgetGroupService;
  // biome-ignore lint/suspicious/noExplicitAny: loose test double of ApiRequestHandler
  let api: any;

  beforeEach(() => {
    api = { get: jest.fn(), post: jest.fn(), put: jest.fn(), patch: jest.fn(), delete: jest.fn() };
    (ApiRequestHandler as unknown as jest.Mock).mockImplementation(() => api);
    service = new ProjectBudgetGroupService(config);
  });

  const expectInvalid = async (options: Record<string, unknown>) => {
    // biome-ignore lint/suspicious/noExplicitAny: deliberately malformed options
    const err = await caught(service.update("g1", options as any));
    expect(err).toBeInstanceOf(ProjectBudgetError);
    expect((err as ProjectBudgetError).kind).toBe("invalid_request");
    expect(api.put).not.toHaveBeenCalled();
  };

  it("returns a response with a top-level data key exactly as received", async () => {
    const answer = { data: { group_id: "inner" }, group_id: "g1", total_amount: 2500 };
    api.put.mockResolvedValue(answer);

    const result = await service.update("g1", { total_amount: 2500 });

    expect(result).toBe(answer);
    expect(result).toEqual({ data: { group_id: "inner" }, group_id: "g1", total_amount: 2500 });
  });

  it("puts a total-only body once and resolves with the response unchanged", async () => {
    const answer = { group_id: "g1", total_amount: 2500 };
    api.put.mockResolvedValue(answer);

    const result = await service.update("g1", { total_amount: 2500 });

    expect(result).toBe(answer);
    expect(api.put).toHaveBeenCalledTimes(1);
    expect(api.put).toHaveBeenCalledWith(`${GROUPS}/g1`, { total_amount: 2500 });
    expect(api.get).not.toHaveBeenCalled();
    expect(api.post).not.toHaveBeenCalled();
    expect(api.patch).not.toHaveBeenCalled();
    expect(api.delete).not.toHaveBeenCalled();
  });

  it("sends both categories and the total when both are given", async () => {
    api.put.mockResolvedValue({});

    await service.update("g1", { categories: { cli: 40 }, total_amount: 100 });

    expect(api.put).toHaveBeenCalledWith(`${GROUPS}/g1`, {
      categories: { cli: { pct: 40 } },
      total_amount: 100,
    });
  });

  it("sends a categories-only body without a total key", async () => {
    api.put.mockResolvedValue({});

    await service.update("g1", { categories: { cli: 40 } });

    expect(api.put).toHaveBeenCalledWith(`${GROUPS}/g1`, { categories: { cli: { pct: 40 } } });
  });

  it("refuses empty options before any put", async () => {
    await expectInvalid({});
  });

  it("refuses empty categories with a total before any put", async () => {
    await expectInvalid({ categories: {}, total_amount: 100 });
  });

  it.each([
    ["NaN", Number.NaN],
    ["Infinity", Number.POSITIVE_INFINITY],
    ["negative Infinity", Number.NEGATIVE_INFINITY],
    ["null", null],
    ["undefined", undefined],
    ["a string", "100"],
  ])("refuses a present total_amount that is %s before any put", async (_name, value) => {
    await expectInvalid({ total_amount: value });
  });

  it("refuses a bad total even beside valid categories", async () => {
    await expectInvalid({ categories: { cli: 40 }, total_amount: Number.NaN });
  });

  it.each([0, -5])("passes a total of %s to the body unchanged", async (value) => {
    api.put.mockResolvedValue({});

    await service.update("g1", { total_amount: value });

    expect(api.put).toHaveBeenCalledWith(`${GROUPS}/g1`, { total_amount: value });
  });

  it("encodes a group id that contains a slash", async () => {
    api.put.mockResolvedValue({});

    await service.update("a/b", { total_amount: 10 });

    expect(api.put).toHaveBeenCalledWith(`${GROUPS}/a%2Fb`, { total_amount: 10 });
  });

  it("rethrows a failed put unchanged", async () => {
    const failure = new Error("boom");
    api.put.mockRejectedValue(failure);

    const err = await caught(service.update("g1", { total_amount: 10 }));

    expect(err).toBe(failure);
  });
});

describe("ProjectBudgetGroupService.update failures", () => {
  const config = { apiDomain: "https://api.example.com", token: "t" };
  let service: ProjectBudgetGroupService;
  // biome-ignore lint/suspicious/noExplicitAny: loose test double of ApiRequestHandler
  let api: any;

  beforeEach(() => {
    api = { get: jest.fn(), post: jest.fn(), put: jest.fn(), patch: jest.fn(), delete: jest.fn() };
    (ApiRequestHandler as unknown as jest.Mock).mockImplementation(() => api);
    service = new ProjectBudgetGroupService(config);
  });

  const envelope = (message: string) => ({ error: { message } });

  it("maps a 400 to invalid_request with the platform reason and no project", async () => {
    const failure = new ApiError(
      "API request failed",
      400,
      undefined,
      undefined,
      envelope("total below allocated"),
    );
    api.put.mockRejectedValue(failure);

    const err = await caught(service.update("g1", { total_amount: 1 }));

    expect(err).toBeInstanceOf(ProjectBudgetError);
    const mapped = err as ProjectBudgetError;
    expect(mapped.kind).toBe("invalid_request");
    expect(mapped.status).toBe(400);
    expect(mapped.reason).toBe("total below allocated");
    expect(mapped.message).toBe("total below allocated");
    expect(mapped.project).toBeUndefined();
    expect(mapped.cause).toBe(failure);
  });

  it("maps a 400 with an empty body to invalid_request with the SDK message", async () => {
    api.put.mockRejectedValue(new ApiError("API request failed", 400));

    const err = (await caught(service.update("g1", { total_amount: 1 }))) as ProjectBudgetError;

    expect(err).toBeInstanceOf(ProjectBudgetError);
    expect(err.kind).toBe("invalid_request");
    expect(err.message).toBe("API request failed");
    expect(err.reason).toBeUndefined();
  });

  it("maps a 403 with the budget-off phrase to unavailable", async () => {
    api.put.mockRejectedValue(
      new ApiError(
        "API request failed",
        403,
        undefined,
        undefined,
        envelope("Feature not available: budget management is disabled"),
      ),
    );

    const err = (await caught(service.update("g1", { total_amount: 1 }))) as ProjectBudgetError;

    expect(err).toBeInstanceOf(ProjectBudgetError);
    expect(err.kind).toBe("unavailable");
    expect(err.status).toBe(403);
  });

  it("maps a 403 with another reason to access_denied", async () => {
    api.put.mockRejectedValue(
      new ApiError(
        "API request failed",
        403,
        undefined,
        undefined,
        envelope("admin role required"),
      ),
    );

    const err = (await caught(service.update("g1", { total_amount: 1 }))) as ProjectBudgetError;

    expect(err).toBeInstanceOf(ProjectBudgetError);
    expect(err.kind).toBe("access_denied");
  });

  it("rejects a 404 with the same NotFoundError instance", async () => {
    const failure = new NotFoundError("Budget group", "g1");
    api.put.mockRejectedValue(failure);

    const err = await caught(service.update("g1", { total_amount: 1 }));

    expect(err).toBe(failure);
  });

  it("rejects a 409 with the same ApiError, not a budget error", async () => {
    const failure = new ApiError(
      "API request failed",
      409,
      undefined,
      undefined,
      envelope("conflict"),
    );
    api.put.mockRejectedValue(failure);

    const err = await caught(service.update("g1", { total_amount: 1 }));

    expect(err).toBe(failure);
    expect(err).not.toBeInstanceOf(ProjectBudgetError);
    expect((err as ApiError).statusCode).toBe(409);
  });

  it("passes a 500 and a network error through unchanged", async () => {
    const server = new ApiError("API request failed", 500);
    api.put.mockRejectedValueOnce(server);
    expect(await caught(service.update("g1", { total_amount: 1 }))).toBe(server);

    const network = new Error("socket hang up");
    api.put.mockRejectedValueOnce(network);
    expect(await caught(service.update("g1", { total_amount: 1 }))).toBe(network);
  });
});
