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

import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "@jest/globals";
import { ApiError } from "../../../src/exceptions";
import { ProjectBudgetError } from "../../../src/models/projectBudget";
import { mapBudgetError, mapProjectListError } from "../../../src/services/projectBudgetErrors";

interface ErrorCase {
  name: string;
  call: "typed" | "list" | "existence_read" | "group_read";
  filter?: boolean;
  status: number;
  body?: unknown;
  body_text?: string;
  expect:
    | { kind: "unmapped" }
    | { kind: "project_not_found" }
    | {
        kind: "unavailable" | "access_denied";
        status: number;
        reason?: string;
        reason_contains?: string;
      };
}

const cases: ErrorCase[] = JSON.parse(
  readFileSync(
    path.resolve(__dirname, "../../../../shared-test-cases/project-budget-errors.json"),
    "utf-8",
  ),
);

const toApiError = (c: ErrorCase): ApiError =>
  c.body_text !== undefined
    ? new ApiError("API request failed", c.status, undefined, undefined, c.body_text)
    : new ApiError("API request failed", c.status, undefined, undefined, c.body);

describe("shared error case table", () => {
  describe.each(cases)("$name", (c) => {
    it("maps as the table expects", () => {
      const error = toApiError(c);
      const result =
        c.call === "list"
          ? mapProjectListError(error, c.filter === true)
          : mapBudgetError(error, "demo");

      if (c.expect.kind === "unmapped" || c.expect.kind === "project_not_found") {
        expect(result).toBe(error);
        return;
      }
      expect(result).toBeInstanceOf(ProjectBudgetError);
      const mapped = result as ProjectBudgetError;
      expect(mapped.kind).toBe(c.expect.kind);
      expect(mapped.status).toBe(c.expect.status);
      expect(mapped.cause).toBe(error);
      if (c.expect.reason !== undefined) {
        expect(mapped.reason).toBe(c.expect.reason);
        expect(mapped.message).toBe(c.expect.reason);
      }
      if (c.expect.reason_contains !== undefined) {
        expect(mapped.reason).toContain(c.expect.reason_contains);
      }
    });
  });
});

describe("mapBudgetError", () => {
  it("passes a budget error through unchanged", () => {
    const original = new ProjectBudgetError("no_budget", "project has no budget: demo");
    expect(mapBudgetError(original, "demo")).toBe(original);
  });

  it("passes a non-API error through unchanged", () => {
    const original = new Error("connect ECONNREFUSED");
    expect(mapBudgetError(original, "demo")).toBe(original);
  });

  it("keeps a 403 without a body as access_denied with the SDK message", () => {
    const error = new ApiError("Forbidden here", 403);
    const mapped = mapBudgetError(error, "demo") as ProjectBudgetError;
    expect(mapped.kind).toBe("access_denied");
    expect(mapped.message).toBe("Forbidden here");
  });

  it("keeps the status and no reason for a body JSON cannot encode", () => {
    const error = new ApiError("Forbidden here", 403, undefined, undefined, { detail: BigInt(1) });
    const mapped = mapBudgetError(error, "demo") as ProjectBudgetError;
    expect(mapped.kind).toBe("access_denied");
    expect(mapped.reason).toBeUndefined();
    expect(mapped.message).toBe("Forbidden here");
  });

  it("takes the details as the reason when the message is empty", () => {
    const error = new ApiError("x", 403, {
      error: { message: "", details: "Only maintainers can change this budget." },
    });
    const mapped = mapBudgetError(error, "demo") as ProjectBudgetError;
    expect(mapped.kind).toBe("access_denied");
    expect(mapped.reason).toBe("Only maintainers can change this budget.");
    expect(mapped.message).toBe("Only maintainers can change this budget.");
  });

  it("keeps the JSON text of an envelope with neither message nor details as the reason", () => {
    const body = { error: { message: "", details: "" } };
    const error = new ApiError("Forbidden here", 403, body);
    const mapped = mapBudgetError(error, "demo") as ProjectBudgetError;
    expect(mapped.kind).toBe("access_denied");
    expect(mapped.reason).toBe(JSON.stringify(body));
  });

  it.each([
    ["an empty string", ""],
    ["null", null],
  ])("keeps no reason for a 403 whose body is %s", (_label, body) => {
    const error = new ApiError("Forbidden here", 403, undefined, undefined, body);
    const mapped = mapBudgetError(error, "demo") as ProjectBudgetError;
    expect(mapped.kind).toBe("access_denied");
    expect(mapped.reason).toBeUndefined();
    expect(mapped.message).toBe("Forbidden here");
  });

  it("keeps the mapped project name", () => {
    const error = new ApiError("x", 403, {
      error: { message: "Feature not available", details: "Budget management is off" },
    });
    const mapped = mapBudgetError(error, "demo") as ProjectBudgetError;
    expect(mapped.project).toBe("demo");
  });
});

describe("mapProjectListError", () => {
  it("passes a non-API error through unchanged", () => {
    const original = new Error("timeout");
    expect(mapProjectListError(original, true)).toBe(original);
  });
});
