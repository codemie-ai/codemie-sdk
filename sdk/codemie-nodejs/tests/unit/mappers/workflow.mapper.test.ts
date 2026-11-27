import { describe, it, expect } from "@jest/globals";
import { WorkflowMapper } from "../../../src/mappers/workflow.mapper";
import type { WorkflowResponse, WorkflowExecutionResponse } from "../../../src/models";
import {
  WorkflowMode,
  ExecutionStatus,
  OUTCOME_UNVERIFIED,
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
        findings_total: 0,
        dropped_count: 0,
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
        findings_total: 0,
        dropped_count: 0,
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

    it("defaults on old-shape bodies", () => {
      const result = WorkflowMapper.mapWorkflowExecutionResponse(base);
      expect(result.findings).toEqual([]);
      expect(result.findings_total).toBe(0);
      expect(result.dropped_count).toBe(0);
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
    });

    it("keeps unknown outcome vocabulary", () => {
      const result = WorkflowMapper.mapSaveResult({
        warnings: [{ id: "x", outcome: "future_outcome" }, { outcome: OUTCOME_UNVERIFIED }],
        coverage: { validated_states: 1, total_states: 2, uncovered_state_ids: ["s2"] },
        warnings_truncated: true,
      });
      expect(result.warnings?.[0].outcome).toBe("future_outcome");
      expect(result.warnings?.[1].outcome).toBe("unverified");
      expect(result.coverage?.total_states).toBe(2);
      expect(result.warnings_truncated).toBe(true);
    });
  });
});
