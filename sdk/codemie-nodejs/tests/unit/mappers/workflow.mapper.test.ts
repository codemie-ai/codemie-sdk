import { describe, it, expect } from "@jest/globals";
import { WorkflowMapper } from "../../../src/mappers/workflow.mapper";
import type {
  ExecutionStatusType,
  WorkflowExecution,
  WorkflowExecutionResponse,
  WorkflowExecutionState,
  WorkflowResponse,
} from "../../../src/models";
import {
  WorkflowMode,
  ExecutionStatus,
  OUTCOME_UNVERIFIED,
  OUTCOME_WARNING,
  type RecoveryView,
  type WorkflowFinding,
} from "../../../src/models/workflow";

describe("WorkflowMapper", () => {
  describe("mapWorkflowResponse", () => {
    it("should correctly map all workflow fields", () => {
      // Arrange
      const apiResponse: WorkflowResponse = {
        id: "workflow-123",
        project: "project-1",
        name: "Test Workflow",
        description: "A test workflow",
        yaml_config: "config: test",
        mode: WorkflowMode.SEQUENTIAL,
        shared: true,
        icon_url: "https://example.com/icon.png",
        date: "2025-01-01",
        update_date: "2025-01-02",
        created_by: {
          username: "user1",
          name: "User One",
        },
      };

      // Act
      const result = WorkflowMapper.mapWorkflowResponse(apiResponse);

      // Assert
      expect(result).toEqual({
        id: "workflow-123",
        project: "project-1",
        name: "Test Workflow",
        description: "A test workflow",
        yaml_config: "config: test",
        mode: WorkflowMode.SEQUENTIAL,
        shared: true,
        icon_url: "https://example.com/icon.png",
        created_date: "2025-01-01",
        update_date: "2025-01-02",
        created_by: {
          username: "user1",
          name: "User One",
        },
      });
    });

    it("should map headroom_config from the response", () => {
      const apiResponse: WorkflowResponse = {
        id: "workflow-123",
        project: "project-1",
        name: "Test Workflow",
        mode: WorkflowMode.SEQUENTIAL,
        shared: false,
        date: "2025-01-01",
        update_date: "2025-01-02",
        created_by: { username: "user1", name: "User One" },
        headroom_config: { strategy: "aggressive" },
      };

      const result = WorkflowMapper.mapWorkflowResponse(apiResponse);

      expect(result.headroom_config).toEqual({ strategy: "aggressive" });
    });

    it("should omit headroom_config when the response has none", () => {
      const apiResponse: WorkflowResponse = {
        id: "workflow-123",
        project: "project-1",
        name: "Test Workflow",
        mode: WorkflowMode.SEQUENTIAL,
        shared: false,
        date: "2025-01-01",
        update_date: "2025-01-02",
        created_by: { username: "user1", name: "User One" },
      };

      const result = WorkflowMapper.mapWorkflowResponse(apiResponse);

      expect("headroom_config" in result).toBe(false);
    });

    it("should handle empty values", () => {
      // Arrange
      const apiResponse: WorkflowResponse = {
        id: "workflow-123",
        project: "project-1",
        name: "",
        description: "",
        yaml_config: "",
        mode: WorkflowMode.SEQUENTIAL,
        shared: false,
        icon_url: "",
        date: "",
        update_date: "",
        created_by: {
          username: "user1",
          name: "User One",
        },
      };

      // Act
      const result = WorkflowMapper.mapWorkflowResponse(apiResponse);

      // Assert
      expect(result).toEqual({
        id: "workflow-123",
        project: "project-1",
        name: "",
        description: "",
        yaml_config: "",
        mode: WorkflowMode.SEQUENTIAL,
        shared: false,
        icon_url: "",
        created_date: "",
        update_date: "",
        created_by: {
          username: "user1",
          name: "User One",
        },
      });
    });
  });

  describe("mapWorkflowExecutionResponse", () => {
    const responseForStatus = (status: ExecutionStatusType): WorkflowExecutionResponse => ({
      id: "exec-123",
      execution_id: "execution-123",
      workflow_id: "workflow-123",
      overall_status: status,
      date: "2025-01-01",
      prompt: "test prompt",
      created_by: { username: "user1", name: "User One" },
    });

    it.each<[keyof typeof ExecutionStatus, ExecutionStatusType]>([
      ["IN_PROGRESS", "In Progress"],
      ["NOT_STARTED", "Not Started"],
      ["INTERRUPTED", "Interrupted"],
      ["FAILED", "Failed"],
      ["SUCCEEDED", "Succeeded"],
      ["ABORTED", "Aborted"],
    ])("preserves legacy %s status", (member, wireValue) => {
      expect(ExecutionStatus[member]).toBe(wireValue);
      const result = WorkflowMapper.mapWorkflowExecutionResponse(responseForStatus(wireValue));
      expect(result.overall_status).toBe(wireValue);
    });

    it.each<["RECOVERING" | "NEEDS_TRIAGE" | "AUTHENTICATION_REQUIRED", ExecutionStatusType]>([
      ["RECOVERING", ExecutionStatus.RECOVERING],
      ["NEEDS_TRIAGE", ExecutionStatus.NEEDS_TRIAGE],
      ["AUTHENTICATION_REQUIRED", ExecutionStatus.AUTHENTICATION_REQUIRED],
    ])("exports and preserves %s status", (wireValue, constant) => {
      expect(constant).toBe(wireValue);
      const result = WorkflowMapper.mapWorkflowExecutionResponse(responseForStatus(wireValue));
      expect(result.overall_status).toBe(wireValue);
    });

    it("accepts new literal values in execution and state status types", () => {
      const executionStatuses: ExecutionStatusType[] = ["RECOVERING", "NEEDS_TRIAGE"];
      const stateStatuses: WorkflowExecutionState["status"][] = ["RECOVERING", "NEEDS_TRIAGE"];
      expect(executionStatuses).toEqual(["RECOVERING", "NEEDS_TRIAGE"]);
      expect(stateStatuses).toEqual(["RECOVERING", "NEEDS_TRIAGE"]);
    });

    it("passes an unknown server status through without validation", () => {
      const response = responseForStatus("FUTURE_STATUS" as ExecutionStatusType);
      expect(WorkflowMapper.mapWorkflowExecutionResponse(response).overall_status).toBe("FUTURE_STATUS");
    });

    it("should correctly map all execution fields", () => {
      // Arrange
      const apiResponse: WorkflowExecutionResponse = {
        id: "exec-123",
        execution_id: "execution-123",
        workflow_id: "workflow-123",
        overall_status: ExecutionStatus.SUCCEEDED,
        date: "2025-01-01",
        prompt: "test prompt",
        updated_date: "2025-01-02",
        created_by: {
          username: "user1",
          name: "User One",
        },
        tokens_usage: {
          input_tokens: 50,
          output_tokens: 50,
        },
      };

      // Act
      const result = WorkflowMapper.mapWorkflowExecutionResponse(apiResponse);

      // Assert
      expect(result).toEqual({
        id: "exec-123",
        execution_id: "execution-123",
        workflow_id: "workflow-123",
        overall_status: ExecutionStatus.SUCCEEDED,
        created_date: "2025-01-01",
        findings: [],
        prompt: "test prompt",
        updated_date: "2025-01-02",
        created_by: {
          username: "user1",
          name: "User One",
        },
        tokens_usage: {
          input_tokens: 50,
          output_tokens: 50,
        },
      });
    });

    it("should handle empty values", () => {
      // Arrange
      const apiResponse: WorkflowExecutionResponse = {
        id: "exec-123",
        execution_id: "execution-123",
        workflow_id: "workflow-123",
        overall_status: ExecutionStatus.NOT_STARTED,
        date: "",
        prompt: "",
        updated_date: "",
        created_by: {
          username: "user1",
          name: "User One",
        },
        tokens_usage: {
          input_tokens: 0,
          output_tokens: 0,
        },
      };

      // Act
      const result = WorkflowMapper.mapWorkflowExecutionResponse(apiResponse);

      // Assert
      expect(result).toEqual({
        id: "exec-123",
        execution_id: "execution-123",
        workflow_id: "workflow-123",
        overall_status: ExecutionStatus.NOT_STARTED,
        created_date: "",
        findings: [],
        prompt: "",
        updated_date: "",
        created_by: {
          username: "user1",
          name: "User One",
        },
        tokens_usage: {
          input_tokens: 0,
          output_tokens: 0,
        },
      });
    });
  });

  describe("execution recovery", () => {
    const base: WorkflowExecutionResponse = {
      id: "1",
      execution_id: "e1",
      workflow_id: "w1",
      overall_status: ExecutionStatus.RECOVERING,
      date: "2025-01-01",
      prompt: "p",
      created_by: { username: "u", name: "U" },
    };

    it("passes a full recovery object through with date strings", () => {
      const recovery: RecoveryView = {
        reason: "pod lost",
        interrupted_step: "state-a",
        attempt: 2,
        last_checkpoint_at: "2025-01-01T10:00:00",
        computed_next_attempt_at: "2025-01-01T10:05:00",
      };
      const result = WorkflowMapper.mapWorkflowExecutionResponse({ ...base, recovery });
      expect(result.recovery).toEqual(recovery);
      expect(typeof result.recovery?.last_checkpoint_at).toBe("string");
    });

    it("keeps null as null", () => {
      const result = WorkflowMapper.mapWorkflowExecutionResponse({ ...base, recovery: null });
      expect(result.recovery).toBeNull();
    });

    it("keeps a recovery object whose fields are all null", () => {
      const recovery: RecoveryView = {
        reason: null,
        interrupted_step: null,
        attempt: null,
        last_checkpoint_at: null,
        computed_next_attempt_at: null,
      };
      const result = WorkflowMapper.mapWorkflowExecutionResponse({ ...base, recovery });
      expect(result.recovery).toEqual(recovery);
    });

    it("emits no recovery key when the body has none", () => {
      const result = WorkflowMapper.mapWorkflowExecutionResponse(base);
      expect("recovery" in result).toBe(false);
    });
  });

  describe("execution findings", () => {
    const base: WorkflowExecutionResponse = {
      id: "1",
      execution_id: "e1",
      workflow_id: "w1",
      overall_status: ExecutionStatus.SUCCEEDED,
      date: "2025-01-01",
      prompt: "p",
      created_by: { username: "u", name: "U" },
    };

    it("keeps findings and counts", () => {
      const findings: WorkflowFinding[] = [{ state_id: "s1", check: "new_check", mode: "warn" }];
      const result = WorkflowMapper.mapWorkflowExecutionResponse({
        ...base,
        findings,
        findings_total: 5,
        dropped_count: 4,
      });
      expect(result.findings).toEqual(findings);
      expect(result.findings_total).toBe(5);
      expect(result.dropped_count).toBe(4);
    });

    it("passes an object provenance through", () => {
      const provenance = { source: "runtime", check_id: "c1" };
      const result = WorkflowMapper.mapWorkflowExecutionResponse({
        ...base,
        findings: [{ state_id: "s1", provenance }],
      });
      expect(result.findings?.[0].provenance).toEqual(provenance);
    });

    it("allows building a WorkflowExecution without the findings fields", () => {
      const execution: WorkflowExecution = {
        id: "1",
        execution_id: "e1",
        workflow_id: "w1",
        overall_status: ExecutionStatus.SUCCEEDED,
        created_date: "2025-01-01",
        prompt: "p",
        created_by: { username: "u", name: "U" },
      };
      expect(execution.findings).toBeUndefined();
    });

    it("defaults findings but keeps absent counters unknown on old-shape bodies", () => {
      const result = WorkflowMapper.mapWorkflowExecutionResponse(base);
      expect(result.findings).toEqual([]);
      expect(result.findings_total).toBeUndefined();
      expect(result.dropped_count).toBeUndefined();
    });

    it("keeps explicit zero counters", () => {
      const result = WorkflowMapper.mapWorkflowExecutionResponse({
        ...base,
        findings: [],
        findings_total: 0,
        dropped_count: 0,
      });
      expect(result.findings_total).toBe(0);
      expect(result.dropped_count).toBe(0);
    });

    it("groups state IDs that match inherited properties", () => {
      const grouped = WorkflowMapper.findingsByState([
        { state_id: "constructor" },
        { state_id: "toString" },
        { state_id: "__proto__" },
        { state_id: "a" },
        { state_id: "constructor" },
      ]);
      expect(grouped["constructor"]).toHaveLength(2);
      expect(grouped["toString"]).toHaveLength(1);
      expect(Object.keys(grouped)).toContain("__proto__");
      expect(grouped["__proto__"]).toHaveLength(1);
      expect(grouped.a).toHaveLength(1);
    });

    it("gives an empty grouping for missing findings", () => {
      expect(WorkflowMapper.findingsByState(undefined)).toEqual({});
      expect(WorkflowMapper.findingsByState(null)).toEqual({});
    });

    it("groups findings by state", () => {
      const grouped = WorkflowMapper.findingsByState([
        { state_id: "a" },
        { state_id: "b" },
        { state_id: "a" },
      ]);
      expect(grouped.a).toHaveLength(2);
      expect(grouped.b).toHaveLength(1);
    });
  });

  describe("mapSaveResult", () => {
    it("keeps data and message keys, defaults warnings", () => {
      const result = WorkflowMapper.mapSaveResult({ id: "w1", message: "ok" });
      expect(result.id).toBe("w1");
      expect(result.message).toBe("ok");
      expect(result.warnings).toEqual([]);
      expect(result.warnings_truncated).toBe(0);
    });

    it("keeps unknown outcome vocabulary", () => {
      const result = WorkflowMapper.mapSaveResult({
        warnings: [{ id: "x", outcome: "future_outcome" }, { outcome: OUTCOME_UNVERIFIED }, { outcome: OUTCOME_WARNING }],
        coverage: { validated_states: 1, total_states: 2, uncovered_state_ids: ["s2"] },
        warnings_truncated: 2,
      });
      expect(result.warnings?.[0].outcome).toBe("future_outcome");
      expect(result.warnings?.[1].outcome).toBe("UNVERIFIED");
      expect(result.warnings?.[1].outcome).toBe(OUTCOME_UNVERIFIED);
      expect(result.warnings?.[1].outcome).not.toBe(result.warnings?.[2].outcome);
      expect(result.warnings?.[2].outcome).toBe(OUTCOME_WARNING);
      expect(result.coverage?.total_states).toBe(2);
      expect(result.warnings_truncated).toBe(2);
    });
  });
});
