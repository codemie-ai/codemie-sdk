import { groupFindingsByState } from "../../../src/models/workflow";
import type { RecoveryView, WorkflowExecution, WorkflowSaveResult } from "../../../src/models/workflow";

// These compile only under `strict`; ts-jest type-checks them.
describe("strict TypeScript consumers", () => {
  it("compiles the CDK workflow ID expression for wrapped and flat IDs", () => {
    const idOf = (result: WorkflowSaveResult): string | undefined =>
      (result.data as { id: string })?.id || (result as { id: string }).id;
    expect(idOf({ warnings: [], warnings_truncated: 0, data: { id: "wrapped" } })).toBe("wrapped");
    expect(idOf({ warnings: [], warnings_truncated: 0, id: "flat" })).toBe("flat");
  });

  it("compiles groupFindingsByState(execution.findings) with optional findings", () => {
    const execution = {} as WorkflowExecution;
    expect(groupFindingsByState(execution.findings)).toEqual({});
  });

  it("compiles a RecoveryView literal and the optional recovery field", () => {
    const recovery: RecoveryView = { reason: "pod lost", attempt: 1, last_checkpoint_at: null };
    const execution = { recovery } as WorkflowExecution;
    expect(execution.recovery?.attempt).toBe(1);
    expect(({} as WorkflowExecution).recovery).toBeUndefined();
  });
});
