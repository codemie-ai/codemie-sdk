import { jest, describe, expect, it, beforeEach } from "@jest/globals";
import { WorkflowExecutionService } from "../../../src/services/workflow_execution";
import { ApiRequestHandler } from "../../../src/utils/http";
import { PaginatedResponse } from "../../../src/models/common";
import {
  ExecutionStatus,
  ExecutionStatusType,
  WorkflowExecutionResponse,
} from "../../../src/models/workflow";
import { WorkflowExecutionStateService } from "../../../src/services/workflow_execution_state";
import { ApiError, NotFoundError } from "../../../src/exceptions";
import { omitKeys } from "../helpers";

jest.mock("../../../src/utils/http", () => ({
  ApiRequestHandler: jest.fn(),
}));

describe("WorkflowExecutionService", () => {
  const domain = "https://api.example.com";
  const token = "test-token";
  const workflowId = "123";
  let apiHandler: jest.Mocked<ApiRequestHandler>;
  let service: WorkflowExecutionService;

  const mockExecution: WorkflowExecutionResponse = {
    id: "1",
    execution_id: "exec-1",
    workflow_id: workflowId,
    overall_status: ExecutionStatus.SUCCEEDED as ExecutionStatusType,
    date: "2023-01-01",
    prompt: "test prompt",
    created_by: {
      username: "user1",
      name: "User One",
    },
  };

  beforeEach(() => {
    apiHandler = {
      client: {} as any,
      get: jest.fn(),
      post: jest.fn(),
      put: jest.fn(),
      delete: jest.fn(),
      stream: jest.fn(),
      request: jest.fn(),
      throwIfResponseError: jest.fn(),
    } as unknown as jest.Mocked<ApiRequestHandler>;
    service = new WorkflowExecutionService(apiHandler, workflowId);
  });

  describe("list", () => {
    const createMockResponse = (
      data: WorkflowExecutionResponse[],
    ): PaginatedResponse<WorkflowExecutionResponse> => ({
      data,
      pagination: {
        total: data.length,
        page: 0,
        per_page: 10,
        pages: Math.ceil(data.length / 10),
      },
    });

    it("should list workflow executions with default parameters", async () => {
      const mockResponse = createMockResponse([mockExecution]);
      apiHandler.get.mockResolvedValue(mockResponse);

      const result = await service.list();

      expect(apiHandler.get).toHaveBeenCalledWith(`/v1/workflows/${workflowId}/executions`, {
        page: 0,
        per_page: 10,
      });
      expect(result).toEqual([
        {
          ...omitKeys(mockExecution, ["date"]),
          created_date: mockExecution.date,
          overall_status: mockExecution.overall_status,
          findings: [],
        },
      ]);
    });

    it("should list workflow executions with custom parameters", async () => {
      const mockExecutions = [mockExecution, { ...mockExecution, id: "2" }];
      const mockResponse = createMockResponse(mockExecutions);
      apiHandler.get.mockResolvedValue(mockResponse);

      const result = await service.list({
        page: 1,
        per_page: 20,
      });

      expect(apiHandler.get).toHaveBeenCalledWith(`/v1/workflows/${workflowId}/executions`, {
        page: 1,
        per_page: 20,
      });
      expect(result).toEqual([
        {
          ...omitKeys(mockExecutions[0], ["date"]),
          created_date: mockExecutions[0].date,
          overall_status: mockExecutions[0].overall_status,
          findings: [],
        },
        {
          ...omitKeys(mockExecutions[1], ["date"]),
          created_date: mockExecutions[1].date,
          overall_status: mockExecutions[1].overall_status,
          findings: [],
        },
      ]);
    });

    it("should handle empty execution list", async () => {
      const mockResponse = createMockResponse([]);
      apiHandler.get.mockResolvedValue(mockResponse);
      const result = await service.list();
      expect(result).toEqual([]);
    });

    it("should handle API errors", async () => {
      const error = new ApiError("Failed to fetch executions");
      apiHandler.get.mockRejectedValue(error);
      await expect(service.list()).rejects.toThrow(error);
    });
  });

  describe("create", () => {
    const mockResponse = {
      execution_id: "exec-1",
      status: ExecutionStatus.IN_PROGRESS as ExecutionStatusType,
    };

    it("should create a new workflow execution with user input", async () => {
      apiHandler.post.mockResolvedValue(mockResponse);
      const result = await service.create("test input");

      expect(apiHandler.post).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions`,
        {
          user_input: "test input",
          file_name: undefined,
          propagate_headers: undefined,
        },
        {},
        undefined,
      );
      expect(result).toEqual(mockResponse);
    });

    it.each([true, false])("sends disable_cache=%s in the body when given", async (value) => {
      apiHandler.post.mockResolvedValue(mockResponse);
      await service.create("go", undefined, undefined, undefined, undefined, undefined, value);

      const body = apiHandler.post.mock.calls[0][1] as Record<string, unknown>;
      expect(body.disable_cache).toBe(value);
    });

    it("leaves disable_cache undefined, so JSON omits it, when not given", async () => {
      apiHandler.post.mockResolvedValue(mockResponse);
      await service.create("go");

      const body = apiHandler.post.mock.calls[0][1] as Record<string, unknown>;
      expect(body.disable_cache).toBeUndefined();
      expect(JSON.stringify(body)).not.toContain("disable_cache");
    });

    it("returns findings_total and dropped_count unchanged", async () => {
      const body = { ...mockResponse, findings_total: 3, dropped_count: 1 };
      apiHandler.post.mockResolvedValue(body);
      const result = await service.create("x");
      expect(result).toEqual(body);
    });

    it("should create a new workflow execution without user input", async () => {
      apiHandler.post.mockResolvedValue(mockResponse);
      const result = await service.create();

      expect(apiHandler.post).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions`,
        {
          user_input: undefined,
          file_name: undefined,
          propagate_headers: undefined,
        },
        {},
        undefined,
      );
      expect(result).toEqual(mockResponse);
    });

    it("should create a workflow execution with tags", async () => {
      apiHandler.post.mockResolvedValue(mockResponse);
      const tags = ["experiment", "sdk-test"];
      const result = await service.create(
        "test input",
        undefined,
        undefined,
        undefined,
        undefined,
        tags,
      );

      expect(apiHandler.post).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions`,
        {
          user_input: "test input",
          file_name: undefined,
          propagate_headers: undefined,
          tags,
        },
        {},
        undefined,
      );
      expect(result).toEqual(mockResponse);
    });

    it("should handle API errors during creation", async () => {
      const error = new ApiError("Creation failed");
      apiHandler.post.mockRejectedValue(error);
      await expect(service.create()).rejects.toThrow(error);
    });
  });

  describe("get", () => {
    it("should get workflow execution by ID", async () => {
      apiHandler.get.mockResolvedValue(mockExecution);
      const result = await service.get("exec-1");

      expect(apiHandler.get).toHaveBeenCalledWith(`/v1/workflows/${workflowId}/executions/exec-1`);
      expect(result).toEqual({
        ...omitKeys(mockExecution, ["date"]),
        created_date: mockExecution.date,
        overall_status: mockExecution.overall_status,
        findings: [],
      });
    });

    it("should handle not found error", async () => {
      const error = new NotFoundError("WorkflowExecution", "exec-1");
      apiHandler.get.mockRejectedValue(error);
      await expect(service.get("exec-1")).rejects.toThrow(error);
    });
  });

  describe("recovery view", () => {
    const recovery = {
      reason: "pod lost",
      interrupted_step: "state-a",
      attempt: 2,
      last_checkpoint_at: "2023-01-01T10:00:00",
      computed_next_attempt_at: "2023-01-01T10:05:00",
    };

    it.each([ExecutionStatus.NEEDS_TRIAGE, ExecutionStatus.RECOVERING])(
      "get returns recovery for a %s execution",
      async (status) => {
        apiHandler.get.mockResolvedValue({
          ...mockExecution,
          overall_status: status as ExecutionStatusType,
          recovery,
        });
        const result = await service.get("exec-1");

        expect(result.overall_status).toBe(status);
        expect(result.recovery).toEqual(recovery);
      },
    );

    it("list items carry recovery: parsed for NEEDS_TRIAGE, null for SUCCEEDED", async () => {
      apiHandler.get.mockResolvedValue({
        data: [
          {
            ...mockExecution,
            overall_status: ExecutionStatus.NEEDS_TRIAGE,
            recovery: { reason: "pod lost", attempt: 1, interrupted_step: null, last_checkpoint_at: null },
          },
          { ...mockExecution, id: "2", overall_status: ExecutionStatus.SUCCEEDED, recovery: null },
        ],
        pagination: { total: 2, page: 0, per_page: 10, pages: 1 },
      });
      const result = await service.list();

      expect(result[0].recovery?.reason).toBe("pod lost");
      expect(result[0].recovery?.attempt).toBe(1);
      expect(result[0].recovery?.interrupted_step).toBeNull();
      expect(result[1].recovery).toBeNull();
    });

    it("list returns items without a recovery key when bodies lack it", async () => {
      apiHandler.get.mockResolvedValue({
        data: [mockExecution, { ...mockExecution, id: "2" }],
        pagination: { total: 2, page: 0, per_page: 10, pages: 1 },
      });
      const result = await service.list();

      expect(result).toHaveLength(2);
      for (const item of result) {
        expect("recovery" in item).toBe(false);
      }
    });

    it.each([ExecutionStatus.NEEDS_TRIAGE, ExecutionStatus.RECOVERING])(
      "abort sends PUT to the abort endpoint for a %s execution and returns the body",
      async (status) => {
        const body = { execution_id: "exec-1", overall_status: status };
        apiHandler.put.mockResolvedValue(body);

        const result = await service.abort("exec-1");

        expect(apiHandler.put).toHaveBeenCalledWith(
          `/v1/workflows/${workflowId}/executions/exec-1/abort`,
        );
        expect(result).toEqual(body);
      },
    );
  });

  describe("states", () => {
    it("should return a workflow execution state service instance", () => {
      const stateService = service.states("exec-1");
      expect(stateService).toBeInstanceOf(WorkflowExecutionStateService);
    });

    it("should pass correct parameters to state service", () => {
      const stateService = service.states("exec-1");
      expect(stateService).toHaveProperty("workflowId", workflowId);
      expect(stateService).toHaveProperty("executionId", "exec-1");
    });
  });

  describe("deleteAll", () => {
    it("should delete all workflow executions", async () => {
      const mockResponse = { success: true };
      apiHandler.delete.mockResolvedValue(mockResponse);

      const result = await service.deleteAll();

      expect(apiHandler.delete).toHaveBeenCalledWith(`/v1/workflows/${workflowId}/executions`);
      expect(result).toEqual(mockResponse);
    });

    it("should handle API errors during deletion", async () => {
      const error = new ApiError("Deletion failed");
      apiHandler.delete.mockRejectedValue(error);
      await expect(service.deleteAll()).rejects.toThrow(error);
    });
  });

  describe("abort", () => {
    it("should abort a running workflow execution", async () => {
      const mockResponse = { success: true };
      apiHandler.put.mockResolvedValue(mockResponse);

      const result = await service.abort("exec-1");

      expect(apiHandler.put).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions/exec-1/abort`,
      );
      expect(result).toEqual(mockResponse);
    });

    it("should handle API errors during abort", async () => {
      const error = new ApiError("Abort failed");
      apiHandler.put.mockRejectedValue(error);
      await expect(service.abort("exec-1")).rejects.toThrow(error);
    });
  });

  describe("resume", () => {
    it("should resume an interrupted workflow execution", async () => {
      const mockResponse = { success: true };
      apiHandler.put.mockResolvedValue(mockResponse);

      const result = await service.resume("exec-1");

      expect(apiHandler.put).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions/exec-1/resume`,
        {},
        { params: { propagate_headers: undefined } },
        undefined,
      );
      expect(result).toEqual(mockResponse);
    });

    it.each([true, false])("sends the disable_cache=%s query flag when given", async (value) => {
      apiHandler.put.mockResolvedValue({ success: true });
      await service.resume("exec-1", undefined, undefined, value);

      expect(apiHandler.put).toHaveBeenCalledWith(
        `/v1/workflows/${workflowId}/executions/exec-1/resume`,
        {},
        { params: { propagate_headers: undefined, disable_cache: value } },
        undefined,
      );
    });

    it("omits the disable_cache query flag when not given", async () => {
      apiHandler.put.mockResolvedValue({ success: true });
      await service.resume("exec-1");

      const config = apiHandler.put.mock.calls[0][2] as { params: Record<string, unknown> };
      expect(config.params).not.toHaveProperty("disable_cache");
    });

    it("should handle API errors during resume", async () => {
      const error = new ApiError("Resume failed");
      apiHandler.put.mockRejectedValue(error);
      await expect(service.resume("exec-1")).rejects.toThrow(error);
    });
  });
});
