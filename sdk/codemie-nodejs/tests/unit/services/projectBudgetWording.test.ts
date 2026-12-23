import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "@jest/globals";
import { ApiError } from "../../../src/exceptions";
import { ProjectBudgetError } from "../../../src/models/projectBudget";
import { mapBudgetError, mapProjectListError } from "../../../src/services/projectBudgetErrors";

const wording: { budget_off_reason: string; enforcement_off_reason: string } = JSON.parse(
  readFileSync(
    path.resolve(__dirname, "../../../../shared-test-cases/project-budget-platform-wording.json"),
    "utf-8",
  ),
);

const failure = (status: number, reason: string) =>
  new ApiError(reason, status, { error: { message: reason } });

describe("platform wording shared with the Python SDK", () => {
  it("classifies the budget-off 403 as unavailable and keeps the platform reason", () => {
    const mapped = mapBudgetError(failure(403, wording.budget_off_reason), "p");

    expect(mapped).toBeInstanceOf(ProjectBudgetError);
    expect((mapped as ProjectBudgetError).kind).toBe("unavailable");
    expect((mapped as ProjectBudgetError).reason).toBe(wording.budget_off_reason);
  });

  it("classifies the enforcement 400 as unavailable for a filtered list", () => {
    const mapped = mapProjectListError(failure(400, wording.enforcement_off_reason), true);

    expect(mapped).toBeInstanceOf(ProjectBudgetError);
    expect((mapped as ProjectBudgetError).kind).toBe("unavailable");
    expect((mapped as ProjectBudgetError).reason).toBe(wording.enforcement_off_reason);
  });

  it("leaves the enforcement 400 unchanged for an unfiltered list", () => {
    const error = failure(400, wording.enforcement_off_reason);

    expect(mapProjectListError(error, false)).toBe(error);
  });
});
